"""Publish an existing relation graph and its event vectors without rewriting the evidence store."""
import argparse
from bisect import bisect_left
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import sys
import os
from uuid import uuid4

import numpy as np
import psycopg
from psycopg.conninfo import conninfo_to_dict, make_conninfo

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.causal import _database_settings, _story_root
from app.dialogue.provider import EMBED_MODEL
from app.dialogue.story_relations import published_relations, unit_vector


def add_film(graph, pg, sha):
    current = pg.execute("""SELECT c.version_key,v.manifest
        FROM story_dialogue.current_version c JOIN story_dialogue.film_version v USING(version_key)
        WHERE c.source_sha256=%s""", (sha,)).fetchone()
    if current is None:
        raise ValueError(f"No published evidence for {sha[:12]}")
    version, manifest = current
    if manifest.get("ready") != "1" or manifest.get("embedding_model") != EMBED_MODEL:
        raise ValueError("Film evidence is not ready in the expected embedding space")
    evidence = {ident: (start, end, body.strip()) for ident, start, end, body in pg.execute("""
        SELECT id,start_ms,end_ms,body FROM story_dialogue.film_evidence WHERE version_key=%s AND kind='event'
        """, (version,))}
    indexed = {ident: (start, end, body.strip()) for ident, start, end, body in graph.execute("""
        SELECT raw_event_id,start_ms,end_ms,body FROM events WHERE film_sha=?
        """, (sha,))}
    if not indexed or indexed != evidence:
        raise ValueError(f"Relation graph does not describe the published event records for {sha[:12]}")

    direct, frames, starts = {}, [], []
    for ident, kind, start, blob in pg.execute("""
        SELECT id,kind,start_ms,vector_send(embedding) FROM story_dialogue.film_evidence
        WHERE version_key=%s AND kind IN ('event','frame') AND embedding IS NOT NULL ORDER BY start_ms,id
        """, (version,)):
        vector = unit_vector(np.frombuffer(bytes(blob)[4:], dtype=">f4").astype("<f4").tobytes())
        if kind == "event":
            direct[ident] = vector
        else:
            starts.append(start)
            frames.append(vector)
    for ident, (start, end, _) in indexed.items():
        vector = direct.get(ident)
        if vector is None:
            matching = frames[bisect_left(starts, start):bisect_left(starts, end)]
            if not matching:
                continue
            mean = np.mean(matching, axis=0)
            if not mean.any():
                continue
            vector = unit_vector(mean.astype("<f4").tobytes())
        graph.execute("INSERT INTO graph_event_vector VALUES (?,?,?)", (sha, ident, vector.astype("<f4").tobytes()))
    graph.execute("INSERT INTO graph_publication VALUES (?,?,?)", (sha, version, EMBED_MODEL))
    return version


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    destination = args.output.resolve()
    if destination.exists():
        raise FileExistsError("Choose a new relation snapshot path")
    temporary = destination.with_name(f".{destination.name}.{uuid4().hex}.part")
    dsn, _ = _database_settings(_story_root(), start_local=False)
    options = conninfo_to_dict(dsn).get("options", "")
    readonly = make_conninfo(dsn, options=options + " -c default_transaction_read_only=on")
    versions = {}
    try:
        with closing(sqlite3.connect(args.source.resolve(strict=True).as_uri() + "?mode=ro", uri=True)) as source, \
                closing(sqlite3.connect(temporary)) as target, psycopg.connect(readonly) as pg:
            source.backup(target)
            with target:
                target.executescript("""CREATE TABLE graph_publication(
                    film_sha TEXT PRIMARY KEY,version_key TEXT NOT NULL,embedding_model TEXT NOT NULL);
                    CREATE TABLE graph_event_vector(
                        film_sha TEXT,raw_event_id TEXT,embedding BLOB NOT NULL,PRIMARY KEY(film_sha,raw_event_id));
                    """)
                for (sha,) in target.execute("SELECT DISTINCT film_sha FROM events ORDER BY 1").fetchall():
                    versions[sha] = add_film(target, pg, sha)
            if target.execute("PRAGMA integrity_check").fetchone() != ("ok",):
                raise ValueError("Invalid relation snapshot")
        if not versions or not all(published_relations(temporary, sha, version) for sha, version in versions.items()):
            raise ValueError("Could not read the complete published relation snapshot")
        os.link(temporary, destination)
    finally:
        temporary.unlink(missing_ok=True)
    with destination.open("rb") as handle:
        print(json.dumps({"versions": versions, "sha256": hashlib.file_digest(handle, "sha256").hexdigest()}))


if __name__ == "__main__":
    main()

