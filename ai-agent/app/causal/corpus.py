"""Versioned evidence and case-time retrieval in an independent PostgreSQL database."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
import hashlib
import math
from pathlib import Path
import re

import psycopg
from psycopg.types.json import Jsonb

from .cloud import DIMENSION
from .media import Media


KINDS = ("asr", "frame", "clip", "scene", "chapter", "event")
SCHEMA_VERSION = "20261129-1"
@dataclass(frozen=True)
class Hit:
    id: str
    film: str
    start_ms: int
    end_ms: int
    kind: str
    text: str
    score: float


@dataclass(frozen=True)
class Document:
    film: str
    start_ms: int
    end_ms: int
    kind: str
    text: str
    asset: Path | None = None
    details: dict | None = None
    key: str = ""

    @property
    def id(self):
        return hashlib.sha256(
            f"{self.film}|{self.kind}|{self.start_ms}|{self.end_ms}|{self.key}".encode()
        ).hexdigest()[:28]


def terms(text: str) -> list[str]:
    words = set()
    for part in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", text.lower()):
        if re.fullmatch(r"[a-z0-9]+", part):
            if len(part) >= 3 and part not in {"the", "was", "and", "with", "what", "does", "that", "this",
                                              "from", "who", "how", "which", "near", "why", "did", "were"}:
                words.add(part)
        else:
            words.update(part[i:i+2] for i in range(len(part)-1))
            if len(part) == 1:
                words.add(part)
    return sorted(words)[:1500]


def vector_literal(numbers):
    return "[" + ",".join(format(x, ".9g") for x in numbers) + "]"


class Corpus:
    def __init__(self, evidence, business_dsn: str, root: Path, cloud, sources):
        self.cloud = cloud
        self.root = root
        self.sources = sources
        self.media = Media(root, sources)
        self.evidence = evidence
        self.business_dsn = business_dsn

    def initialize(self):
        with psycopg.connect(self.business_dsn) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS video (
                    id text PRIMARY KEY, title text NOT NULL, source_sha256 text NOT NULL,
                    duration_ms integer NOT NULL CHECK (duration_ms>0)
                );
                CREATE TABLE IF NOT EXISTS ingest_stage (
                    video_id text REFERENCES video(id), stage text NOT NULL,
                    state text NOT NULL, details text, updated_at timestamptz NOT NULL DEFAULT now(),
                    PRIMARY KEY(video_id,stage)
                );
            """)
        with self.evidence.connection() as conn:
            conn.execute(f"""
                CREATE EXTENSION IF NOT EXISTS vector;
                CREATE TABLE IF NOT EXISTS source_video (
                    id text PRIMARY KEY, title text NOT NULL,
                    source_sha256 text NOT NULL, duration_ms integer NOT NULL,
                    schema_version text NOT NULL, embedding_model text NOT NULL
                );
                CREATE INDEX IF NOT EXISTS source_video_content ON source_video(source_sha256);
                CREATE TABLE IF NOT EXISTS evidence (
                    id text PRIMARY KEY,
                    film text NOT NULL REFERENCES source_video(id),
                    start_ms integer NOT NULL, end_ms integer NOT NULL,
                    kind text NOT NULL, body text NOT NULL,
                    asset_path text, details jsonb NOT NULL DEFAULT '{{}}',
                    lexemes text[] NOT NULL,
                    embedding vector({DIMENSION}) NOT NULL,
                    CHECK (0 <= start_ms AND start_ms < end_ms),
                    UNIQUE(film,id)
                );
                CREATE INDEX IF NOT EXISTS evidence_timeline ON evidence(film,kind,start_ms,end_ms);
                CREATE INDEX IF NOT EXISTS evidence_words ON evidence USING gin(lexemes);
                CREATE TABLE IF NOT EXISTS evidence_entity (
                    film text NOT NULL, name_key text NOT NULL, label text NOT NULL, kind text NOT NULL,
                    PRIMARY KEY(film,name_key), FOREIGN KEY(film) REFERENCES source_video(id)
                );
                CREATE TABLE IF NOT EXISTS evidence_mention (
                    film text NOT NULL, event_id text NOT NULL, name_key text NOT NULL, role text NOT NULL,
                    PRIMARY KEY(film,event_id,name_key,role),
                    FOREIGN KEY(film,event_id) REFERENCES evidence(film,id),
                    FOREIGN KEY(film,name_key) REFERENCES evidence_entity(film,name_key)
                );
                CREATE INDEX IF NOT EXISTS evidence_mention_by_entity
                    ON evidence_mention(film,name_key,event_id);
                CREATE TABLE IF NOT EXISTS evidence_relation (
                    film text NOT NULL, left_id text NOT NULL, right_id text NOT NULL, kind text NOT NULL,
                    observation text NOT NULL DEFAULT '',
                    PRIMARY KEY(film,left_id,right_id,kind),
                    FOREIGN KEY(film,left_id) REFERENCES evidence(film,id),
                    FOREIGN KEY(film,right_id) REFERENCES evidence(film,id)
                );
                CREATE INDEX IF NOT EXISTS evidence_relation_reverse
                    ON evidence_relation(film,right_id);
            """)

    def register_sources(self):
        with psycopg.connect(self.business_dsn) as conn:
            for source in self.sources.values():
                conn.execute("INSERT INTO video VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                             (source.film, source.title, source.sha256, source.duration_ms))
                match = conn.execute("SELECT source_sha256 FROM video WHERE id=%s", (source.film,)).fetchone()
                if match[0] != source.sha256:
                    raise ValueError(f"Source bytes changed for {source.film}; use a fresh run database")
        with self.evidence.connection() as conn:
            for source in self.sources.values():
                expected = (source.sha256, SCHEMA_VERSION, self.cloud.embed_model)
                conn.execute(
                    "INSERT INTO source_video VALUES (%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    (source.film, source.title, source.sha256, source.duration_ms, SCHEMA_VERSION,
                     self.cloud.embed_model),
                )
                current = conn.execute(
                    "SELECT source_sha256,schema_version,embedding_model FROM source_video WHERE id=%s",
                    (source.film,),
                ).fetchone()
                if tuple(current.values()) != expected:
                    raise ValueError(f"Evidence identity differs for {source.film}; use a fresh database")

    def stage(self, film, stage, state, details=None):
        with psycopg.connect(self.business_dsn) as conn:
            conn.execute("""
                INSERT INTO ingest_stage (video_id,stage,state,details) VALUES (%s,%s,%s,%s)
                ON CONFLICT (video_id,stage) DO UPDATE
                SET state=EXCLUDED.state,details=EXCLUDED.details,updated_at=now()
            """, (film, stage, state, details))

    def duration_ms(self, film):
        return self.sources[film].duration_ms

    def clip(self, film, start_ms, end_ms):
        return self.media.cut(film, start_ms, end_ms)

    def frame(self, film, at_ms):
        return self.media.frame(film, at_ms)

    def preview_frame(self, film, start_ms, end_ms):
        with self.evidence.connection() as conn:
            row = conn.execute("""
                SELECT asset_path FROM evidence
                WHERE film=%s AND kind='frame' AND start_ms >= %s AND start_ms < %s
                    AND asset_path IS NOT NULL
                ORDER BY abs(start_ms - %s), start_ms LIMIT 1
            """, (film, start_ms, end_ms, (start_ms + end_ms) // 2)).fetchone()
        if row:
            path = (self.root / row["asset_path"]).resolve()
            if path.is_relative_to(self.root / "assets"):
                return path
        return None

    def existing(self, film, kind, *, build_variant=None):
        sql = "SELECT id FROM evidence WHERE film=%s AND kind=%s"
        params = (film, kind)
        if build_variant is not None:
            sql += " AND details->>'build_variant'=%s"
            params += (build_variant,)
        with self.evidence.connection() as conn:
            return {row["id"] for row in conn.execute(sql, params)}

    def store(self, entries):
        if not entries:
            return
        dataset = [(
            doc.id, doc.film, doc.start_ms, doc.end_ms, doc.kind, doc.text,
            str(doc.asset.relative_to(self.root)) if doc.asset else None, Jsonb(doc.details or {}),
            terms(doc.text), vector_literal(vector),
        ) for doc, vector in entries]
        with self.evidence.connection() as conn, conn.cursor() as cur:
            cur.executemany("""
                INSERT INTO evidence(id,film,start_ms,end_ms,kind,body,asset_path,details,lexemes,embedding)
                VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s::vector)
                ON CONFLICT (id) DO UPDATE SET
                    body=EXCLUDED.body,asset_path=EXCLUDED.asset_path,details=EXCLUDED.details,
                    lexemes=EXCLUDED.lexemes,embedding=EXCLUDED.embedding
                WHERE EXCLUDED.details->>'build_variant' IS NOT NULL AND
                    evidence.details->>'build_variant' IS DISTINCT FROM EXCLUDED.details->>'build_variant'
            """, dataset)

    def range(self, film, start_ms, end_ms, *, kinds=("asr",), limit=32):
        with self.evidence.connection() as conn:
            rows = conn.execute("""
                SELECT id,film,start_ms,end_ms,kind,body
                FROM evidence WHERE film=%s AND kind=ANY(%s) AND start_ms<%s AND end_ms>%s
                ORDER BY start_ms,end_ms,id LIMIT %s
            """, (film, list(kinds), round(end_ms), round(start_ms), limit))
            return [self._hit(row, 0) for row in rows]

    @staticmethod
    def _hit(row, score, lane=None):
        return Hit(row["id"], row["film"], row["start_ms"], row["end_ms"],
                   lane or row["kind"], row["body"], float(score))

    def _query(self, query, instruction):
        return vector_literal(self.cloud.embed([("text", query)], instruction=instruction)[0])

    def search(self, film, query, *, kinds=KINDS, limit=8, start_ms=None, end_ms=None,
               lexical=True, instruction=None):
        return list(self._search(film, query, tuple(dict.fromkeys(kinds)), limit, start_ms, end_ms,
                                 lexical, instruction))

    def _search(self, film, query, kinds, limit, start_ms, end_ms, lexical, instruction):
        if not kinds or set(kinds) - set(KINDS):
            raise ValueError(f"Unsupported evidence lane: {kinds}")
        if not query.strip() or limit < 1:
            return ()
        low = 0 if start_ms is None else max(0, int(start_ms))
        high = self.duration_ms(film) if end_ms is None else min(self.duration_ms(film), math.ceil(end_ms))
        if high <= low:
            return ()
        vector = self._query(query, instruction)
        lexemes = terms(query) if lexical else []
        ranks = defaultdict(float)
        found = {}
        with self.evidence.connection() as conn:
            for lane in kinds:
                kind = lane
                where = "film=%s AND kind=%s AND start_ms<%s AND end_ms>%s"
                inputs = (film, kind, high, low)
                rows = conn.execute(
                    f"""SELECT id,film,start_ms,end_ms,kind,body,embedding <=> %s::vector AS distance
                        FROM evidence WHERE {where}
                        ORDER BY distance,id LIMIT %s""",
                    (vector, *inputs, limit),
                ).fetchall()
                for number, row in enumerate(rows):
                    if len(kinds) == 1 and not lexemes:
                        ranks[row["id"]] = 1 - row["distance"]
                    else:
                        ranks[row["id"]] += 1.0 / (30 + number) + 0.008 * (1 - row["distance"])
                    found[row["id"]] = (row, lane)
                if lexemes and kind != "frame":
                    matches = conn.execute(
                        f"""SELECT id,film,start_ms,end_ms,kind,body,
                            (SELECT count(*) FROM unnest(lexemes) AS word WHERE word=ANY(%s)) AS hits
                            FROM evidence WHERE {where} AND lexemes && %s
                            ORDER BY hits DESC, id LIMIT %s""",
                        (lexemes, *inputs, lexemes, limit),
                    ).fetchall()
                    for number, row in enumerate(matches):
                        ranks[row["id"]] += 0.7 / (30 + number)
                        found.setdefault(row["id"], (row, lane))
        # Limit near-identical overlapping windows so that several scenes survive a mixed-lane search.
        ordered = sorted(found, key=lambda key: (-ranks[key], key))
        selected = []
        deferred = []
        for key in ordered:
            row, lane = found[key]
            hit = self._hit(row, ranks[key], lane)
            near_duplicate = len(kinds) > 1 and any(
                hit.kind == past.kind and abs(hit.start_ms - past.start_ms) < 2000
                for past in selected
            )
            (deferred if near_duplicate else selected).append(hit)
            if len(selected) >= limit:
                break
        return tuple((selected + deferred)[:limit])
