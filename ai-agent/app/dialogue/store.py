"""Atomically publish immutable evidence generations and search a pinned version."""
from contextlib import closing
from pathlib import Path
import json
import sqlite3

import numpy as np
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from .provider import DIMENSIONS, EMBED_MODEL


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
    embedding_model text NOT NULL,
    embedding vector(2048) NOT NULL,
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


def publish(sqlite_path, seal, dsn):
    sha = seal["source_sha256"]
    with closing(sqlite3.connect(Path(sqlite_path).resolve().as_uri() + "?mode=ro", uri=True)) as local, psycopg.connect(dsn) as pg:
        pg.execute("SELECT pg_advisory_xact_lock(hashtext('streamflex:dialogue:schema'))")
        pg.execute("CREATE SCHEMA IF NOT EXISTS story_dialogue")
        pg.execute("SET LOCAL search_path TO story_dialogue, public")
        pg.execute(SCHEMA)
        meta = dict(local.execute("SELECT key,value FROM meta"))
        if meta.get("ready") != "1" or meta["source_sha256"] != sha or meta["embedding_model"] != EMBED_MODEL:
            raise ValueError("Attempted to publish an unsealed repair snapshot")
        key = sha + ":" + seal["index_sha256"]
        existing = pg.execute("SELECT 1 FROM film_version WHERE version_key=%s", (key,)).fetchone()
        if not existing:
            pg.execute("INSERT INTO film_version VALUES (%s,%s,%s,%s)", (key, sha, seal["index_sha256"], Jsonb(meta)))
            data = local.execute("SELECT id,kind,start_ms,end_ms,body,asset_path,source,source_ref,embedding_model,vector FROM evidence ORDER BY id")
            with pg.cursor().copy("COPY film_evidence (version_key,id,kind,start_ms,end_ms,body,asset_path,source,source_ref,embedding_model,embedding) FROM STDIN") as writer:
                for *fields, raw in data:
                    vector = np.frombuffer(raw, dtype="<f4")
                    if vector.shape != (DIMENSIONS,) or fields[-1] != EMBED_MODEL:
                        raise ValueError("Unexpected vector representation in staged evidence")
                    writer.write_row((key, *fields, vector_text(vector)))
            with pg.cursor().copy("COPY evidence_link (version_key,parent_id,child_id) FROM STDIN") as writer:
                for parent, child in local.execute("SELECT parent_id,child_id FROM constituents"):
                    writer.write_row((key, parent, child))
            with pg.cursor().copy("COPY evidence_derivation (version_key,id,model,request_id,details) FROM STDIN") as writer:
                for id_, model, req, clarity, uncertainty, payload in local.execute(
                        "SELECT evidence_id,model,request_id,clarity,uncertainty,payload_json FROM audio_review_details"):
                    details = {"clarity": clarity, "uncertainty": uncertainty, "source_evidence": json.loads(payload)}
                    writer.write_row((key,id_,model,req,json.dumps(details,ensure_ascii=False)))
                for id_,model,req in local.execute("SELECT id,model,request_id FROM text_summaries"):
                    writer.write_row((key,id_,model,req,"{}"))
            pg.execute("ANALYZE film_evidence")
        checks = pg.execute("""SELECT kind,count(*),min(vector_dims(embedding)),max(vector_dims(embedding)),
                            count(*) FILTER (WHERE embedding_model<>%s) FROM film_evidence
                            WHERE version_key=%s GROUP BY kind""", (EMBED_MODEL,key)).fetchall()
        if {k:n for k,n,*_ in checks} != seal["groups"] or any(lo!=DIMENSIONS or hi!=DIMENSIONS or wrong for _,_,lo,hi,wrong in checks):
            raise RuntimeError("PostgreSQL evidence failed verification")
        # Confirm byte-identical vectors across all rows with a binary pgvector round trip.
        # vector_send starts with a 4-byte dimension/reserved header followed by big-endian floats.
        source_vectors = iter(local.execute("SELECT id,vector FROM evidence ORDER BY id"))
        for id_, data in pg.execute("SELECT id,vector_send(embedding) FROM film_evidence WHERE version_key=%s ORDER BY id COLLATE \"C\"", (key,)):
            expected_id, expected_bytes = next(source_vectors)
            if expected_id != id_ or np.frombuffer(bytes(data)[4:], dtype=">f4").astype("<f4").tobytes() != expected_bytes:
                raise RuntimeError(f"Published vector differs for {id_}")
        links = pg.execute("SELECT count(*) FROM evidence_link WHERE version_key=%s",(key,)).fetchone()[0]
        derivations = pg.execute("SELECT count(*) FROM evidence_derivation WHERE version_key=%s",(key,)).fetchone()[0]
        pg.execute("""INSERT INTO current_version VALUES (%s,%s)
                   ON CONFLICT(source_sha256) DO UPDATE SET version_key=EXCLUDED.version_key""",(sha,key))
        version = pg.execute("SELECT extversion FROM pg_extension WHERE extname='vector'").fetchone()[0]
    return {"database": "story_dialogue", "extension": "pgvector", "version": version, "dimensions": DIMENSIONS,
            "rows": sum(seal["groups"].values()), "source_links": links, "derivation_records": derivations, "evidence_sha256": seal["index_sha256"],
            "vectors_byte_verified": True}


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
            if not row or row["manifest"].get("ready") != "1":
                raise ValueError("No matching published PG index for this film")
            records = pg.execute("""SELECT id,kind,start_ms,end_ms,body,asset_path,source FROM film_evidence
                                  WHERE version_key=%s ORDER BY start_ms,end_ms,kind,id""", (self.key,)).fetchall()
        return row["manifest"], records

    def similarities(self, vector, sha):
        if self.sha != sha or len(vector) != DIMENSIONS:
            raise ValueError("Query and film must match the published embedding space")
        with psycopg.connect(self.dsn) as pg:
            pg.execute("SET LOCAL search_path TO story_dialogue, public")
            rows = pg.execute("SELECT id,1-(embedding <=> %s::vector) FROM film_evidence WHERE version_key=%s",
                              (vector_text(vector), self.key)).fetchall()
        return dict(rows)

    def dialogue_links(self, parents):
        with psycopg.connect(self.dsn) as pg:
            rows = pg.execute("""SELECT l.parent_id, l.child_id
                FROM story_dialogue.evidence_link l
                JOIN story_dialogue.film_evidence e
                  ON e.version_key=l.version_key AND e.id=l.child_id
                WHERE l.version_key=%s AND l.parent_id=ANY(%s)
                  AND e.kind IN ('subtitle','asr','turn','ocr')
                ORDER BY l.parent_id,e.start_ms,e.end_ms,e.id""", (self.key, parents)).fetchall()
        return rows
