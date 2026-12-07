"""Publish and read relation tables tied to an immutable evidence version."""
from collections import defaultdict
from contextlib import closing
from functools import lru_cache
import json
from pathlib import Path
import sqlite3

import numpy as np
import psycopg
from psycopg.types.json import Jsonb

from .provider import EMBED_MODEL
from .relation_ingest import RelationRows
from .story_relations import IDF_SCHEME, Entity, FilmRelations, entity_idf, unit_vector

SCHEMA = """
CREATE TABLE IF NOT EXISTS relation_entity (
    version_key text NOT NULL REFERENCES film_version,
    entity_id text NOT NULL, kind text NOT NULL CHECK(kind IN ('person', 'object')),
    name text NOT NULL, aliases jsonb NOT NULL, event_count integer NOT NULL CHECK(event_count > 0),
    idf double precision NOT NULL, embedding vector(2048) NOT NULL,
    PRIMARY KEY(version_key,entity_id)
);
CREATE TABLE IF NOT EXISTS relation_event (
    version_key text NOT NULL, evidence_id text NOT NULL, embedding vector(2048),
    PRIMARY KEY(version_key,evidence_id),
    FOREIGN KEY(version_key,evidence_id) REFERENCES film_evidence(version_key,id)
);
CREATE TABLE IF NOT EXISTS relation_membership (
    version_key text NOT NULL, evidence_id text NOT NULL, entity_id text NOT NULL, role text NOT NULL,
    PRIMARY KEY(version_key,evidence_id,entity_id),
    FOREIGN KEY(version_key,evidence_id) REFERENCES relation_event,
    FOREIGN KEY(version_key,entity_id) REFERENCES relation_entity
);
CREATE TABLE IF NOT EXISTS relation_next (
    version_key text NOT NULL, earlier text NOT NULL, later text NOT NULL,
    PRIMARY KEY(version_key,earlier,later), CHECK(earlier <> later),
    FOREIGN KEY(version_key,earlier) REFERENCES relation_event,
    FOREIGN KEY(version_key,later) REFERENCES relation_event
);
"""


def _from_pg_vector(value):
    return np.frombuffer(bytes(value)[4:], dtype=">f4").astype("<f4").tobytes() if value is not None else None


def relation_inputs(dsn, key):
    """Read existing evidence and vectors for a graph-only backfill."""
    with psycopg.connect(dsn) as db:
        events = tuple((ident, start, end, body, _from_pg_vector(vector))
                       for ident, start, end, body, vector in db.execute("""
        SELECT id,start_ms,end_ms,body,vector_send(embedding) FROM story_dialogue.film_evidence
        WHERE version_key=%s AND kind='event' ORDER BY start_ms,end_ms,id
        """, (key,)))
        frames = tuple((start, _from_pg_vector(vector)) for start, vector in db.execute("""
        SELECT start_ms,vector_send(embedding) FROM story_dialogue.film_evidence
        WHERE version_key=%s AND kind='frame' AND embedding IS NOT NULL ORDER BY start_ms,id
        """, (key,)))
        observed = dict(db.execute("""SELECT id,details->'entity_mentions' FROM story_dialogue.evidence_derivation
              WHERE version_key=%s AND details ? 'entity_mentions'""", (key,)))
        dialogue = ()
        if len(observed) < len(events):
            dialogue = tuple(db.execute("""SELECT start_ms,end_ms,body FROM story_dialogue.film_evidence
                WHERE version_key=%s AND kind IN ('subtitle','asr') ORDER BY start_ms,end_ms,id""", (key,)))
    return events, frames, observed, dialogue


def write_relations(db, key, graph):
    """Insert the graph inside the transaction that publishes its source version."""
    from .store import vector_text

    existing = db.execute("SELECT manifest->'relation_graph' FROM film_version WHERE version_key=%s", (key,)).fetchone()
    event_ids = {row[0] for row in db.execute("SELECT id FROM film_evidence WHERE version_key=%s AND kind='event'", (key,))}
    if not event_ids or event_ids != {ident for ident, _ in graph.events}:
        raise ValueError("关系索引事件与当前证据版本不一致")
    if existing and existing[0] and existing[0].get("entities", 0) > 0:
        metadata = existing[0]
        if metadata.get("idf_scheme") != IDF_SCHEME:
            with db.cursor() as cursor:
                cursor.executemany("UPDATE relation_entity SET idf=%s WHERE version_key=%s AND entity_id=%s",
                                   ((entity_idf(len(event_ids), count), key, ident) for ident, count in db.execute(
                                       "SELECT entity_id,event_count FROM relation_entity WHERE version_key=%s", (key,))))
            metadata["idf_scheme"] = IDF_SCHEME
            db.execute("UPDATE film_version SET manifest=manifest || %s WHERE version_key=%s",
                       (Jsonb({"relation_graph": metadata}), key))
        return metadata
    if not graph.entities:
        return None

    def vector(raw):
        return vector_text(np.frombuffer(raw, dtype="<f4")) if raw is not None else None

    with db.cursor().copy("COPY relation_entity FROM STDIN") as copy:
        for ident, kind, name, aliases, count, idf, raw in graph.entities:
            copy.write_row((key, ident, kind, name, json.dumps(aliases, ensure_ascii=False), count, idf, vector(raw)))
    if existing and existing[0]:
        # Repair an older timeline-only graph without discarding its evidence or event rows.
        with db.cursor() as cursor:
            cursor.executemany("""INSERT INTO relation_event VALUES (%s,%s,%s)
                ON CONFLICT(version_key,evidence_id) DO UPDATE SET embedding=EXCLUDED.embedding""",
                               ((key, ident, vector(raw)) for ident, raw in graph.events))
            cursor.executemany("INSERT INTO relation_next VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
                               ((key, earlier, later) for earlier, later in graph.adjacent))
    else:
        with db.cursor().copy("COPY relation_event FROM STDIN") as copy:
            for ident, raw in graph.events:
                copy.write_row((key, ident, vector(raw)))
        with db.cursor().copy("COPY relation_next FROM STDIN") as copy:
            for earlier, later in graph.adjacent:
                copy.write_row((key, earlier, later))
    with db.cursor().copy("COPY relation_membership FROM STDIN") as copy:
        for event, entity, role in graph.memberships:
            copy.write_row((key, event, entity, role))
    counts = db.execute("""SELECT
        (SELECT count(*) FROM relation_entity WHERE version_key=%s),
        (SELECT count(*) FROM relation_event WHERE version_key=%s),
        (SELECT count(*) FROM relation_membership WHERE version_key=%s),
        (SELECT count(*) FROM relation_next WHERE version_key=%s)""", (key,) * 4).fetchone()
    if counts != (len(graph.entities), len(graph.events), len(graph.memberships), len(graph.adjacent)):
        raise ValueError("关系表发布行数与已验证快照不一致")
    metadata = {"format": 1, "embedding_model": EMBED_MODEL, "idf_scheme": IDF_SCHEME,
                "entities": counts[0], "events": counts[1],
                "links": counts[2], "adjacent": counts[3], "normalization": graph.receipt}
    db.execute("UPDATE film_version SET manifest=manifest || %s WHERE version_key=%s",
               (Jsonb({"relation_graph": metadata}), key))
    return metadata


def read_graph(dsn, key):
    with psycopg.connect(dsn) as db:
        db.execute("SET LOCAL search_path TO story_dialogue,public")
        meta = db.execute("SELECT manifest->'relation_graph' FROM film_version WHERE version_key=%s", (key,)).fetchone()
        if (not meta or not meta[0] or meta[0].get("format") != 1 or meta[0].get("embedding_model") != EMBED_MODEL
                or meta[0].get("entities", 0) <= 0):
            return None
        meta = meta[0]
        entities = tuple((*fields, _from_pg_vector(vector)) for *fields, vector in db.execute("""SELECT
            entity_id,kind,name,aliases,event_count,idf,vector_send(embedding)
            FROM relation_entity WHERE version_key=%s ORDER BY entity_id""", (key,)))
        events = tuple((ident, _from_pg_vector(vector)) for ident, vector in db.execute("""SELECT
            evidence_id,vector_send(embedding) FROM relation_event WHERE version_key=%s ORDER BY evidence_id""", (key,)))
        memberships = tuple(db.execute("""SELECT evidence_id,entity_id,role FROM relation_membership
                                          WHERE version_key=%s ORDER BY evidence_id,entity_id""", (key,)))
        adjacent = tuple(db.execute("SELECT earlier,later FROM relation_next WHERE version_key=%s ORDER BY earlier,later", (key,)))
    if tuple(map(len, (entities, events, memberships, adjacent))) != tuple(meta[k] for k in ("entities", "events", "links", "adjacent")):
        raise ValueError("Published relation graph is incomplete")
    return RelationRows(entities, events, memberships, adjacent, meta["normalization"])


class _MissingGraph(LookupError):
    pass


@lru_cache(maxsize=12)
def _pg_relations(dsn, key):
    graph = read_graph(dsn, key)
    if graph is None:
        raise _MissingGraph(key)
    entities = {ident: Entity.from_counts(aliases, len(graph.events), degree, raw, kind == "object")
                for ident, kind, _name, aliases, degree, _idf, raw in graph.entities}
    event_entities, entity_events, adjacent = defaultdict(list), defaultdict(list), defaultdict(list)
    for event, entity, _role in graph.memberships:
        event_entities[event].append(entity)
        entity_events[entity].append(event)
    for first, second in graph.adjacent:
        adjacent[first].append(second)
        adjacent[second].append(first)
    vectors = {ident: unit_vector(raw) for ident, raw in graph.events if raw is not None}
    return FilmRelations(entities, dict(event_entities), dict(entity_events),
                         {event: sorted(near) for event, near in adjacent.items()}, vectors)


def pg_relations(dsn, key):
    try:
        return _pg_relations(dsn, key)
    except _MissingGraph:
        return None


def legacy_rows(path, sha, key):
    if not path or not Path(path).is_file():
        return None
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        match = db.execute("SELECT 1 FROM graph_publication WHERE film_sha=? AND version_key=? AND embedding_model=?",
                           (sha, key, EMBED_MODEL)).fetchone()
        if not match:
            return None
        count = db.execute("SELECT count(*) FROM events WHERE film_sha=?", (sha,)).fetchone()[0]
        entities, links = [], []
        for kind, table, pk, edge in (("person", "persons", "person_id", "rel_person_event"),
                                      ("object", "objects", "object_id", "rel_event_object")):
            for ident, name, aliases, degree, raw in db.execute(f"""SELECT {pk},name,aliases_json,event_count,embedding
                FROM {table} WHERE film_sha=? ORDER BY {pk}""", (sha,)):
                unit_vector(raw)
                entities.append((ident, kind, name, json.loads(aliases), degree, entity_idf(count, degree), raw))
            links.extend(db.execute(f"""SELECT e.raw_event_id,m.{pk},m.role FROM {edge} m
                JOIN events e USING (film_sha,event_id) WHERE m.film_sha=? ORDER BY 1,2""", (sha,)))
        events = tuple(db.execute("""SELECT e.raw_event_id,v.embedding FROM events e
            LEFT JOIN graph_event_vector v USING (film_sha,raw_event_id) WHERE e.film_sha=? ORDER BY 1""", (sha,)))
        adjacent = tuple(db.execute("""SELECT a.raw_event_id,b.raw_event_id FROM rel_event_next r
            JOIN events a ON a.film_sha=r.film_sha AND a.event_id=r.src_event_id
            JOIN events b ON b.film_sha=r.film_sha AND b.event_id=r.dst_event_id
            WHERE r.film_sha=? ORDER BY 1,2""", (sha,)))
    if not entities:
        return None
    return RelationRows(tuple(entities), events, tuple(sorted(links)), adjacent, {"source": "reused_snapshot"})
