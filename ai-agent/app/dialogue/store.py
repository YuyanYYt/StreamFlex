"""Atomically publish immutable evidence generations and search a pinned version."""
from contextlib import closing
import hashlib
from pathlib import Path
import json
import sqlite3
import time

import numpy as np
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from ..jobs import check_cancelled
from .provider import DIMENSIONS, EMBED_MODEL
from .relation_store import SCHEMA as RELATION_SCHEMA, write_relations
from .schema import ALL_EVIDENCE, FRAME_ONLY


SCHEMA = """
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS film_version (
    version_key text PRIMARY KEY,
    source_sha256 text NOT NULL,
    evidence_sha256 text NOT NULL,
    manifest jsonb NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS film_version_identity ON film_version(source_sha256,evidence_sha256);
CREATE TABLE IF NOT EXISTS current_version (source_sha256 text PRIMARY KEY, version_key text NOT NULL REFERENCES film_version);
CREATE TABLE IF NOT EXISTS film_evidence (
    version_key text REFERENCES film_version,
    id text NOT NULL,
    kind text NOT NULL,
    start_ms integer NOT NULL,
    end_ms integer NOT NULL,
    body text NOT NULL,
    asset_path text NOT NULL,
    source text NOT NULL,
    source_ref text NOT NULL,
    embedding_model text,
    embedding vector(2048),
    PRIMARY KEY (version_key,id),
    CHECK (start_ms >= 0 AND end_ms > start_ms)
);
CREATE INDEX IF NOT EXISTS film_evidence_time ON film_evidence(version_key,kind,start_ms);
CREATE TABLE IF NOT EXISTS evidence_link (
    version_key text NOT NULL,
    parent_id text NOT NULL,
    child_id text NOT NULL,
    PRIMARY KEY (version_key,parent_id,child_id),
    FOREIGN KEY (version_key,parent_id) REFERENCES film_evidence,
    FOREIGN KEY (version_key,child_id) REFERENCES film_evidence
);
CREATE TABLE IF NOT EXISTS evidence_derivation (
    version_key text NOT NULL,
    id text NOT NULL,
    model text NOT NULL,
    request_id text NOT NULL,
    details jsonb NOT NULL,
    PRIMARY KEY (version_key,id),
    FOREIGN KEY (version_key,id) REFERENCES film_evidence
);
"""


def vector_text(vector):
    # Nine significant decimal digits round-trip an IEEE single-precision float.
    return "[" + ",".join(format(value, ".9g") for value in vector) + "]"


def prepare_publication(pg, *, cancelled=None):
    if cancelled is None:
        pg.execute("SELECT pg_advisory_xact_lock(hashtext('streamflex:dialogue:schema'))")
    else:
        while not pg.execute("SELECT pg_try_advisory_xact_lock(hashtext('streamflex:dialogue:schema'))").fetchone()[0]:
            check_cancelled(cancelled)
            time.sleep(0.1)
        check_cancelled(cancelled)
    pg.execute("CREATE SCHEMA IF NOT EXISTS story_dialogue")
    pg.execute("SET LOCAL search_path TO story_dialogue, public")
    pg.execute(SCHEMA + RELATION_SCHEMA)
    old_constraints = pg.execute("""SELECT 1 FROM pg_attribute WHERE attrelid='film_evidence'::regclass
        AND attname IN ('embedding','embedding_model') AND attnotnull""").fetchone()
    if old_constraints:
        pg.execute("ALTER TABLE film_evidence ALTER COLUMN embedding DROP NOT NULL, ALTER COLUMN embedding_model DROP NOT NULL")


def verify_version(pg, key, groups, scope):
    counts = pg.execute("""SELECT kind,count(*),count(embedding),min(vector_dims(embedding)),max(vector_dims(embedding)),
           count(*) FILTER (WHERE embedding_model IS DISTINCT FROM CASE WHEN embedding IS NOT NULL THEN %s END)
           FROM film_evidence WHERE version_key=%s GROUP BY kind""", (EMBED_MODEL,key)).fetchall()
    if {kind: rows for kind, rows, *_ in counts} != groups or not groups.get("frame"):
        raise RuntimeError("PostgreSQL evidence failed row verification")
    for kind, rows, vectors, low, high, wrong_model in counts:
        expected = rows if scope == ALL_EVIDENCE or kind == "frame" else 0
        if vectors != expected or wrong_model or (expected and (low != DIMENSIONS or high != DIMENSIONS)):
            raise RuntimeError(f"PostgreSQL evidence failed vector verification for {kind}")
    return sum(row[2] for row in counts)


def activate(pg, sha, key):
    pg.execute("""INSERT INTO current_version VALUES (%s,%s)
                ON CONFLICT(source_sha256) DO UPDATE SET version_key=EXCLUDED.version_key""", (sha,key))


def valid_manifest(meta, sha):
    return (isinstance(meta, dict) and meta.get("ready") == "1"
            and meta.get("source_sha256") == sha and meta.get("embedding_model") == EMBED_MODEL
            and meta.get("embedding_scope", ALL_EVIDENCE) in (ALL_EVIDENCE, FRAME_ONLY))


def publish(sqlite_path, seal, dsn, *, candidate=False, cancelled=None):
    check_cancelled(cancelled)
    sha = seal["source_sha256"]
    with closing(sqlite3.connect(Path(sqlite_path).resolve().as_uri() + "?mode=ro", uri=True)) as local, psycopg.connect(dsn) as pg:
        prepare_publication(pg, cancelled=cancelled)
        meta = dict(local.execute("SELECT key,value FROM meta"))
        scope = seal["embedding_scope"]
        if not valid_manifest(meta, sha) or meta.get("embedding_scope", ALL_EVIDENCE) != scope:
            raise ValueError("Attempted to publish an unsealed repair snapshot")
        key = sha + ":" + seal["index_sha256"]
        existing = pg.execute("""SELECT manifest FROM film_version
            WHERE version_key=%s AND source_sha256=%s AND evidence_sha256=%s""",
            (key, sha, seal["index_sha256"])).fetchone()
        if existing and not valid_manifest(existing[0], sha):
            raise ValueError("已有证据版本的清单无效")
        if not existing:
            pg.execute("INSERT INTO film_version VALUES (%s,%s,%s,%s)", (key, sha, seal["index_sha256"], Jsonb(meta)))
            data = local.execute("SELECT id,kind,start_ms,end_ms,body,asset_path,source,source_ref,embedding_model,vector FROM evidence ORDER BY id")
            with pg.cursor().copy("COPY film_evidence (version_key,id,kind,start_ms,end_ms,body,asset_path,source,source_ref,embedding_model,embedding) FROM STDIN") as writer:
                for *fields, raw in data:
                    check_cancelled(cancelled)
                    if raw is None:
                        writer.write_row((key, *fields, None))
                        continue
                    vector = np.frombuffer(raw, dtype="<f4")
                    if vector.shape != (DIMENSIONS,) or fields[-1] != EMBED_MODEL:
                        raise ValueError("Unexpected vector representation in staged evidence")
                    writer.write_row((key, *fields, vector_text(vector)))
            with pg.cursor().copy("COPY evidence_link (version_key,parent_id,child_id) FROM STDIN") as writer:
                for parent, child in local.execute("SELECT parent_id,child_id FROM constituents"):
                    writer.write_row((key, parent, child))
            observations = {}
            if local.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='event_observations'").fetchone():
                observations = dict(local.execute("SELECT event_id,mentions FROM event_observations"))
            with pg.cursor().copy("COPY evidence_derivation (version_key,id,model,request_id,details) FROM STDIN") as writer:
                for id_, model, req, clarity, uncertainty, payload in local.execute(
                        "SELECT evidence_id,model,request_id,clarity,uncertainty,payload_json FROM audio_review_details"):
                    details = {"clarity": clarity, "uncertainty": uncertainty, "source_evidence": json.loads(payload)}
                    writer.write_row((key,id_,model,req,json.dumps(details,ensure_ascii=False)))
                for id_,model,req in local.execute("SELECT id,model,request_id FROM text_summaries"):
                    details = {"entity_mentions": json.loads(observations[id_])} if id_ in observations else {}
                    writer.write_row((key,id_,model,req,json.dumps(details,ensure_ascii=False)))
            pg.execute("ANALYZE film_evidence")
        check_cancelled(cancelled)
        vector_rows = verify_version(pg, key, seal["groups"], scope)
        # Confirm byte-identical vectors across all embedded rows with a binary pgvector round trip.
        # vector_send starts with a 4-byte dimension/reserved header followed by big-endian floats.
        source_vectors = local.execute("SELECT id,vector FROM evidence WHERE vector IS NOT NULL ORDER BY id")
        pg_vectors = pg.execute("""SELECT id,vector_send(embedding) FROM film_evidence
                                WHERE version_key=%s AND embedding IS NOT NULL ORDER BY id COLLATE \"C\"""", (key,))
        for (expected_id, expected_bytes), (id_, data) in zip(source_vectors, pg_vectors, strict=True):
            check_cancelled(cancelled)
            if expected_id != id_ or np.frombuffer(bytes(data)[4:], dtype=">f4").astype("<f4").tobytes() != expected_bytes:
                raise RuntimeError(f"Published vector differs for {id_}")
        links = pg.execute("SELECT count(*) FROM evidence_link WHERE version_key=%s",(key,)).fetchone()[0]
        derivations = pg.execute("SELECT count(*) FROM evidence_derivation WHERE version_key=%s",(key,)).fetchone()[0]
        source_links = local.execute("SELECT count(*) FROM constituents").fetchone()[0]
        source_derivations = local.execute("SELECT (SELECT count(*) FROM audio_review_details)+(SELECT count(*) FROM text_summaries)").fetchone()[0]
        if vector_rows != seal["vector_rows"] or links != source_links or derivations != source_derivations:
            raise RuntimeError("PostgreSQL publication failed vector or source count verification")
        check_cancelled(cancelled)
        if candidate and existing:
            graph = existing[0].get("relation_graph")
        else:
            graph = write_relations(pg, key, seal["relations"]) if "relations" in seal else None
        if not candidate:
            activate(pg, sha, key)
        version = pg.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()[0]
        check_cancelled(cancelled)
    return {"database": "story_dialogue", "extension": "pgvector", "version": version, "dimensions": DIMENSIONS,
            "rows": sum(seal["groups"].values()), "source_links": links, "derivation_records": derivations, "evidence_sha256": seal["index_sha256"],
            "embedding_scope": scope, "vector_rows": vector_rows, "vectors_byte_verified": True, "relation_graph": graph}


def attach_relations(dsn, sha, key, graph):
    """Backfill relations for an already published version without rebuilding any evidence."""
    with psycopg.connect(dsn) as pg:
        prepare_publication(pg)
        current = pg.execute("SELECT version_key FROM current_version WHERE source_sha256=%s FOR UPDATE", (sha,)).fetchone()
        if current != (key,):
            raise ValueError("补建图谱期间证据版本发生变化")
        return write_relations(pg, key, graph)


def reuse_frame_index(source, current, dsn, *, relations=None, candidate=False, cancelled=None):
    """Publish a new version from already-verified evidence, keeping the old version readable."""
    sha = source.sha256
    previous = current["version_key"]
    check_cancelled(cancelled)
    identity = hashlib.sha256(f"frame-index-v1:{previous}".encode())
    if candidate and relations is not None:
        # A graph-only repair needs its own immutable version even when all frames match.
        for rows in (relations.entities, relations.events, relations.memberships, relations.adjacent):
            for fields in rows:
                identity.update(json.dumps(fields, default=lambda raw: hashlib.sha256(raw).hexdigest()).encode())
    digest = identity.hexdigest()
    key = f"{sha}:{digest}"
    with psycopg.connect(dsn) as pg:
        prepare_publication(pg, cancelled=cancelled)
        if candidate:
            row = pg.execute("""SELECT manifest FROM film_version
                WHERE source_sha256=%s AND version_key=%s AND evidence_sha256=%s""",
                (sha, previous, current["evidence_version"])).fetchone()
        else:
            row = pg.execute("""SELECT v.manifest FROM current_version c JOIN film_version v USING(version_key)
                              WHERE c.source_sha256=%s AND v.version_key=%s FOR UPDATE OF c""", (sha, previous)).fetchone()
        if not row or not valid_manifest(row[0], sha):
            raise ValueError("The reusable evidence version is no longer current")
        meta = {**row[0], "embedding_scope": FRAME_ONLY, "source_path": str(source.path)}
        meta.pop("relation_graph", None)
        groups = dict(pg.execute("SELECT kind,count(*) FROM film_evidence WHERE version_key=%s GROUP BY kind", (previous,)))
        exists = pg.execute("""SELECT manifest FROM film_version
                            WHERE version_key=%s AND source_sha256=%s AND evidence_sha256=%s""",
                            (key, sha, digest)).fetchone()
        if exists and not valid_manifest(exists[0], sha):
            raise ValueError("复用目标的证据清单无效")
        if not exists:
            pg.execute("INSERT INTO film_version VALUES (%s,%s,%s,%s)", (key, sha, digest, Jsonb(meta)))
            pg.execute("""INSERT INTO film_evidence
                SELECT %s,id,kind,start_ms,end_ms,body,asset_path,source,source_ref,
                       CASE WHEN kind='frame' THEN embedding_model END, CASE WHEN kind='frame' THEN embedding END
                FROM film_evidence WHERE version_key=%s""", (key, previous))
            pg.execute("""INSERT INTO evidence_link SELECT %s,parent_id,child_id FROM evidence_link
                          WHERE version_key=%s""", (key, previous))
            pg.execute("""INSERT INTO evidence_derivation SELECT %s,id,model,request_id,details FROM evidence_derivation
                          WHERE version_key=%s""", (key, previous))
        check_cancelled(cancelled)
        verify_version(pg, key, groups, FRAME_ONLY)
        changed = pg.execute("""SELECT 1 FROM film_evidence old
            LEFT JOIN film_evidence new ON new.version_key=%s AND new.id=old.id
            WHERE old.version_key=%s AND (
                ROW(new.kind,new.start_ms,new.end_ms,new.body,new.asset_path,new.source,new.source_ref)
                   IS DISTINCT FROM ROW(old.kind,old.start_ms,old.end_ms,old.body,old.asset_path,old.source,old.source_ref)
                OR (old.kind='frame' AND vector_send(new.embedding) IS DISTINCT FROM vector_send(old.embedding))
            ) LIMIT 1""", (key, previous)).fetchone()
        if changed:
            raise RuntimeError("Reused evidence or frame vectors differ from the published source")
        for table in ("evidence_link", "evidence_derivation"):
            before, after = pg.execute(f"""SELECT count(*) FILTER (WHERE version_key=%s),count(*) FILTER (WHERE version_key=%s)
                                          FROM {table} WHERE version_key IN (%s,%s)""", (previous, key, previous, key)).fetchone()
            if before != after:
                raise RuntimeError(f"Reused {table} differs in count from the published source")
        if relations is not None and not (candidate and exists):
            write_relations(pg, key, relations)
        if not candidate:
            activate(pg, sha, key)
        check_cancelled(cancelled)
    return digest


class PgStore:
    def __init__(self, sha, dsn, key):
        self.key = key
        self.sha = sha
        self.dsn = dsn

    def load(self):
        with psycopg.connect(self.dsn, row_factory=dict_row) as pg:
            pg.execute("SET LOCAL search_path TO story_dialogue, public")
            row = pg.execute("SELECT manifest FROM film_version WHERE version_key=%s AND source_sha256=%s",
                             (self.key,self.sha)).fetchone()
            if not row or not valid_manifest(row["manifest"], self.sha):
                raise ValueError("No matching published PG index for this film")
            records = pg.execute("""SELECT id,kind,start_ms,end_ms,body,asset_path,source FROM film_evidence
                                  WHERE version_key=%s ORDER BY start_ms,end_ms,kind,id""", (self.key,)).fetchall()
        return row["manifest"], records

    def similarities(self, vector, sha):
        if self.sha != sha or len(vector) != DIMENSIONS:
            raise ValueError("Query and film must match the published embedding space")
        with psycopg.connect(self.dsn) as pg:
            pg.execute("SET LOCAL search_path TO story_dialogue, public")
            rows = pg.execute("""SELECT id,1-(embedding <=> %s::vector) FROM film_evidence
                              WHERE version_key=%s AND kind='frame' AND embedding IS NOT NULL""",
                              (vector_text(vector), self.key)).fetchall()
        return dict(rows)

    def source_links(self, parents):
        with psycopg.connect(self.dsn) as pg:
            rows = pg.execute("""SELECT l.parent_id, l.child_id
                FROM story_dialogue.evidence_link l
                JOIN story_dialogue.film_evidence e
                  ON e.version_key=l.version_key AND e.id=l.child_id
                WHERE l.version_key=%s AND l.parent_id=ANY(%s)
                ORDER BY l.parent_id,e.start_ms,e.end_ms,e.id""", (self.key, parents)).fetchall()
        return rows
