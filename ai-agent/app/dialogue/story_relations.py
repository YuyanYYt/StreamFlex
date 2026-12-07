"""Read and search a version-pinned person, event and object index."""
from collections import Counter, defaultdict
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
import json
import logging
import math
from pathlib import Path
import sqlite3

import numpy as np

from .evidence_context import term_weight, terms
from .provider import EMBED_MODEL

logger = logging.getLogger(__name__)
IDF_SCHEME = "smoothed-event-frequency-v2"
SEMANTIC_ENTRY_MIN_COSINE = 0.44
SEMANTIC_ENTRY_MIN_IDF = 1.45
# log1p(N / df) >= 1.35 expressed as a film-wide event share, independent of the ranking IDF.
MAX_IMPLICIT_BRIDGE_SHARE = 1.0 / math.expm1(1.35)


def entity_idf(event_count, degree):
    return math.log((event_count + 1.0) / (degree + 0.5)) + 1.0


@dataclass(frozen=True)
class Entity:
    aliases: tuple[str, ...]
    idf: float
    vector: np.ndarray
    is_object: bool
    event_share: float

    @classmethod
    def from_counts(cls, aliases, event_count, degree, raw_vector, is_object):
        if not 0 < degree <= event_count:
            raise ValueError("Relation entity frequency must be within the film's event count")
        return cls(tuple(aliases), entity_idf(event_count, degree), unit_vector(raw_vector),
                   is_object, degree / event_count)


@dataclass(frozen=True)
class FilmRelations:
    entities: dict[str, Entity]
    event_entities: dict[str, tuple[str, ...]]
    entity_events: dict[str, tuple[str, ...]]
    adjacent: dict[str, tuple[str, ...]]
    event_vectors: dict[str, np.ndarray]

    def expand(self, index, question, prior_questions, vector, seeds):
        wanted = terms(question)
        query = np.asarray(vector, dtype=np.float32)
        query = query / np.linalg.norm(query)
        weights, literal, prior, direct = {}, set(), [], []
        for key, entity in self.entities.items():
            similar = float(np.dot(query, entity.vector))
            named = any(alias in question for alias in entity.aliases)
            previous = not named and any(alias in prior_questions for alias in entity.aliases)
            weights[key] = (entity.idf * (0.45 + max(0.0, similar))
                            + 2.8 * named + 0.7 * previous + 0.35 * entity.is_object)
            if named:
                literal.add(key)
            if named or (similar >= SEMANTIC_ENTRY_MIN_COSINE and entity.idf >= SEMANTIC_ENTRY_MIN_IDF):
                direct.append(key)
            elif previous:
                prior.append(key)
        if len(direct) < 2 and prior:
            direct.append(max(prior, key=lambda key: (weights[key], key)))

        alias_words = {key: terms(" ".join(entity.aliases[:3])) for key, entity in self.entities.items()}
        lexical_hints = defaultdict(set)
        seen, used_bridges = set(seeds), set()
        expanded = []

        def candidates(keys, bridge=False):
            scores = defaultdict(float)
            for key in keys:
                weight = weights[key] * (1.25 if bridge and self.entities[key].is_object else 1)
                for ident in self.entity_events.get(key, ()):
                    if ident not in seen:
                        scores[ident] += weight
                        lexical_hints[ident].update(alias_words[key])
            return scores

        def event_score(ident, relation):
            row = index.by_id[ident]
            event_vector = self.event_vectors.get(ident)
            similarity = float(np.dot(query, event_vector)) if event_vector is not None else 0.25
            specificity = max((self.entities[key].idf * 0.18 for key in self.event_entities.get(ident, ())
                               if self.entities[key].is_object and self.entities[key].idf >= 1.6), default=0)
            lexical = term_weight(row.words, wanted | lexical_hints[ident], index.idf)
            return 0.35 * (relation + specificity) + 2.2 * similarity + 0.55 * lexical / math.sqrt(max(4, len(row.words)))

        def take(scores, limit, minimum):
            buckets, found = Counter(), set()
            ordered = sorted(((event_score(ident, w), ident) for ident, w in scores.items()
                              if ident in index.by_id and ident not in seen),
                             key=lambda item: (-item[0], item[1]))
            for score, ident in ordered:
                if score < minimum or len(found) >= limit:
                    break
                bucket = index.by_id[ident].start_ms // 24000
                if buckets[bucket] < 2:
                    buckets[bucket] += 1
                    found.add(ident)
                    expanded.append((score, ident))
            seen.update(found)
            return found

        frontier = take(candidates(direct), 10, 0.95) | seeds
        for hop, (bridge_limit, event_limit) in enumerate(((6, 6), (4, 4))):
            if not frontier:
                break
            linked = {key for ident in frontier for key in self.event_entities.get(ident, ())}
            eligible = (key for key in linked - used_bridges
                        if key in literal or self.entities[key].event_share <= MAX_IMPLICIT_BRIDGE_SHARE)
            bridges = sorted(eligible, key=lambda key: (-weights[key], key))[:bridge_limit]
            used_bridges.update(bridges)
            scores = candidates(bridges, bridge=True)
            if hop == 0:
                strongest = sorted(frontier, key=lambda ident: (-event_score(ident, 1), ident))[:4]
                for ident in strongest:
                    for adjacent in self.adjacent.get(ident, ()):
                        if adjacent not in seen:
                            scores[adjacent] += 1.6
            frontier = take(scores, event_limit, 1.05)
        return [index.by_id[ident] for _, ident in sorted(expanded, key=lambda item: (-item[0], item[1]))]


def unit_vector(raw):
    vector = np.frombuffer(raw, dtype="<f4")
    if vector.shape != (2048,) or not np.isfinite(vector).all():
        raise ValueError("Invalid relation index vector")
    norm = np.linalg.norm(vector)
    if not norm:
        raise ValueError("Empty relation index vector")
    return vector / norm


@lru_cache(maxsize=12)
def _read_graph(path, identity, sha, version):
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        if not db.execute("SELECT 1 FROM graph_publication WHERE film_sha=? AND version_key=? AND embedding_model=?",
                          (sha, version, EMBED_MODEL)).fetchone():
            return None
        count = db.execute("SELECT count(*) FROM events WHERE film_sha=?", (sha,)).fetchone()[0]
        entities, event_entities, entity_events, adjacent = {}, defaultdict(list), defaultdict(list), defaultdict(list)
        for table, identifier, is_object in (("persons", "person_id", False), ("objects", "object_id", True)):
            for key, aliases, degree, vector in db.execute(
                    f"SELECT {identifier},aliases_json,event_count,embedding FROM {table} WHERE film_sha=?", (sha,)):
                entities[key] = Entity.from_counts(json.loads(aliases), count, degree, vector, is_object)
        if not entities:
            return None
        for table, identifier in (("rel_person_event", "person_id"), ("rel_event_object", "object_id")):
            for ident, key in db.execute(f"""SELECT e.raw_event_id,r.{identifier} FROM {table} r
                    JOIN events e USING(event_id,film_sha) WHERE r.film_sha=? ORDER BY 1,2""", (sha,)):
                if key in entities:
                    event_entities[ident].append(key)
                    entity_events[key].append(ident)
        for earlier, later in db.execute("""SELECT a.raw_event_id,b.raw_event_id FROM rel_event_next r
                JOIN events a ON a.film_sha=r.film_sha AND a.event_id=r.src_event_id
                JOIN events b ON b.film_sha=r.film_sha AND b.event_id=r.dst_event_id
                WHERE r.film_sha=? ORDER BY 1,2""", (sha,)):
            adjacent[earlier].append(later)
            adjacent[later].append(earlier)
        vectors = {ident: unit_vector(raw) for ident, raw in db.execute(
            "SELECT raw_event_id,embedding FROM graph_event_vector WHERE film_sha=?", (sha,))}
    return FilmRelations(entities, dict(event_entities), dict(entity_events), dict(adjacent), vectors)


def published_relations(path, sha, version):
    if not path:
        return None
    try:
        path = Path(path).expanduser().resolve()
        if not path.is_file():
            return None
        stat = path.stat()
        return _read_graph(path, (stat.st_ino, stat.st_mtime_ns, stat.st_size), sha, version)
    except (OSError, sqlite3.Error, TypeError, ValueError):
        logger.warning("Could not open the optional story relation index for film %s", sha[:12])
        return None

