"""Film-scoped, evidence-first question answering over the frozen Doubao index."""

from __future__ import annotations

from array import array
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from ..causal.cloud import file_digest
from .provider import ArkError, PLAYBACK_FINAL_MODEL, PLAYBACK_GATE_MODEL, TEXT_COMPARISONS, final_effort
from .presentation import VIEWER_STYLE, clean_prose, matches_viewer_language, read_answer, viewer_language
from time import monotonic
try:
    import numpy as np
except ImportError:
    np = None


FRAME_THRESHOLD = 0.30
MAX_FRAME_SCENES = 5
RAW_TEXT = {"asr", "subtitle", "turn", "ocr"}
OVERVIEW = {"chapter", "scene"}
DIRECT = RAW_TEXT | {"observation"}
SOFT_SEARCH_ROUNDS = 2
MAX_SEARCH_ROUNDS = 3
MAX_REVIEW_WINDOWS = 2
FRAME_SPACING = 2000


def save(path, value):
    path = Path(path)
    staged = path.with_suffix(path.suffix + ".part")
    staged.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    staged.replace(path)


def normalized(text):
    return "".join(re.findall(r"[\w\u3400-\u9fff]+", str(text).casefold()))


def terms(text):
    # Same character-bigram and Latin-token representation as the original experiment.
    result = set()
    for part in re.findall(r"[\u3400-\u9fff]+|[a-z0-9]+", str(text).casefold()):
        if part.isascii():
            if len(part) >= 3:
                result.add(part)
        else:
            result.update(part[i:i + 2] for i in range(max(1, len(part) - 1)))
    return result


def json_object(text, *, reject_arrays=False):
    decoder = json.JSONDecoder()
    for match in re.finditer(r"[\[{]" if reject_arrays else r"\{", text):
        try:
            value, _ = decoder.raw_decode(text[match.start():])
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
        if reject_arrays and isinstance(value, list):
            raise ValueError("模型返回了顶层数组，缺少答复对象")
    raise ValueError("The evidence controller returned no JSON object")


@dataclass
class Row:
    id: str
    kind: str
    start_ms: int
    end_ms: int
    body: str
    asset_path: str
    source: str
    words: set
    vector: array | None = None
    norm: float = 0.0

    @property
    def mid(self):
        return (self.start_ms + self.end_ms) // 2


class Index:
    def __init__(self, database, media, pg_store=None):
        self.path = Path(database).resolve()
        self.media = Path(media).resolve()
        self.pg_store = pg_store

        with ThreadPoolExecutor(max_workers=1) as pool:
            checksum = pool.submit(file_digest, self.media)
            if pg_store is not None:
                self.meta, items = pg_store.load()
            else:
                with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
                    db.row_factory = sqlite3.Row
                    self.meta = {r[0]: r[1] for r in db.execute("SELECT key,value FROM meta")}
                    sql = """SELECT id,kind,start_ms,end_ms,body,asset_path,source,
                        CASE WHEN kind='frame' THEN vector END AS vector
                        FROM evidence ORDER BY start_ms,end_ms,kind,id"""
                    items = db.execute(sql).fetchall()
                    self.local_links = defaultdict(list)
                    for parent, child in db.execute("SELECT parent_id,child_id FROM constituents ORDER BY 1,2"):
                        self.local_links[parent].append(child)
            if self.meta.get("ready") != "1" or self.meta.get("embedding_model") != "doubao-embedding-vision-251215":
                raise ValueError("Only the published Doubao index is eligible for this run")
            self.sha = self.meta["source_sha256"]
            self.duration = int(self.meta["duration_ms"])
            if checksum.result() != self.sha:
                raise ValueError("Source video checksum differs from the evidence index")
        self.rows = []
        for item in items:
            body = item["body"] or ""
            vec = item["vector"] if pg_store is None else None
            numbers = None
            norm = 0.0
            if vec is not None:
                numbers = array("f")
                numbers.frombytes(bytes(vec))
                if sys.byteorder != "little":
                    numbers.byteswap()
                if len(numbers) != 2048:
                    raise ValueError(f"Wrong vector dimension in {item['id']}")
                norm = (float(np.linalg.norm(np.frombuffer(numbers, dtype=np.float32))) if np is not None
                        else math.sqrt(sum(n * n for n in numbers)))
                if not math.isfinite(norm) or norm == 0:
                    raise ValueError(f"Invalid evidence embedding in {item['id']}")
            self.rows.append(Row(str(item["id"]), item["kind"], int(item["start_ms"]), int(item["end_ms"]),
                                 body, item["asset_path"] or "", item["source"] or "", terms(body), numbers, norm))
        self.rows.sort(key=lambda r: (r.start_ms, r.end_ms, r.kind, r.id))
        self.by_id = {row.id: row for row in self.rows}
        self.by_kind = defaultdict(list)
        for row in self.rows:
            self.by_kind[row.kind].append(row)
        self.timeline = {}
        for kind, rows in self.by_kind.items():
            ends = []
            for row in rows:
                ends.append(max(ends[-1] if ends else 0, row.end_ms))
            self.timeline[kind] = ([row.start_ms for row in rows], ends)
        self.raw = [r for r in self.rows if r.kind in RAW_TEXT]
        vector_rows = [r for r in self.rows if r.vector is not None]
        if (pg_store is None and not vector_rows) or not self.rows:
            raise ValueError("Doubao vector index contains no vectors")
        self.vector_positions = {r.id: i for i, r in enumerate(vector_rows)}
        if np is not None and pg_store is None:
            self.unit_vectors = np.asarray([r.vector for r in vector_rows], dtype=np.float32)
            self.unit_vectors /= np.asarray([r.norm for r in vector_rows], dtype=np.float32)[:, None]
        self.postings = defaultdict(list)
        for row in self.rows:
            for word in row.words:
                self.postings[word].append(row.id)
        self.idf = {word: math.log1p(len(self.rows) / len(ids)) for word, ids in self.postings.items()}

    def source_links(self, parents):
        if not parents:
            return {}
        ids = list(dict.fromkeys(parent.id for parent in parents))
        if self.pg_store is not None:
            pairs = self.pg_store.source_links(ids)
        else:
            pairs = ((parent, child) for parent in ids for child in self.local_links.get(parent, []))
        grouped = defaultdict(list)
        for parent, child in pairs:
            if child in self.by_id:
                grouped[parent].append(self.by_id[child])
        return grouped

    def linked_dialogue(self, parents, focus, *, links=None):
        if links is None:
            links = self.source_links(parents)
        result = {}
        focus_terms = terms(focus)
        for parent in parents:
            rows = [row for row in links.get(parent.id, []) if row.kind in RAW_TEXT and row.body]
            captions = [row for row in rows if row.kind in {"subtitle", "ocr"}]
            selected = [row for row in rows if row.kind != "asr" or "复听" in row.source
                        or not any(c.start_ms < row.end_ms and c.end_ms > row.start_ms for c in captions)]
            relevant = focus_terms | parent.words
            selected.sort(key=lambda row: (-len(row.words & relevant), row.start_ms, row.end_ms, row.id))
            result[parent.id] = sorted(selected[:24], key=lambda row: (row.start_ms, row.end_ms, row.id))
        return result

    def overlapping(self, kind, start, end):
        starts, max_ends = self.timeline.get(kind, ((), ()))
        left = bisect_right(max_ends, start)
        right = bisect_left(starts, end)
        return [row for row in self.by_kind.get(kind, [])[left:right] if row.end_ms > start]

    def scene_for_frame(self, frame):
        containing = self.overlapping("scene", frame.start_ms, frame.end_ms)
        # In the overlap between consecutive scene windows assign a frame to the later scene.
        return containing[-1] if containing else None

    def related_evidence(self, parent, links):
        start, end = parent.start_ms, parent.end_ms
        if parent.kind == "frame":
            # A stored frame is a 1 ms point. It is the sample for the next 2 seconds.
            end = min(int(self.meta.get("video_end_ms", self.duration)), start + FRAME_SPACING)
        related = {row.id: row for row in links.get(parent.id, [])}
        for kind in self.by_kind:
            # The sample representing a dialogue line can start just before it.
            left = start - FRAME_SPACING + 1 if kind == "frame" and parent.kind != "frame" else start
            related.update((row.id, row) for row in self.overlapping(kind, left, end))
        related.pop(parent.id, None)
        return sorted(related.values(), key=lambda row: (row.start_ms, row.end_ms, row.kind, row.id))

    def edge_scenes(self, scope):
        scenes = self.by_kind.get("scene", [])
        if scope == "opening":
            return scenes[:2]
        if scope == "ending":
            return scenes[-2:][::-1]
        return []

    def keyword_scores(self, query):
        scores = {}
        for word in sorted(terms(query) & self.idf.keys()):
            weight = self.idf[word]
            for ident in self.postings[word]:
                count, score = scores.get(ident, (0, 0.0))
                scores[ident] = count + 1, score + weight
        return scores

    def search(self, query, vector, *, keyword_task=None):
        if len(vector) != 2048:
            raise ValueError("Query vector is not in the 2048-dimensional index space")
        norm = math.sqrt(sum(n * n for n in vector))
        if not math.isfinite(norm) or norm == 0:
            raise ValueError("Invalid query embedding")
        if self.pg_store is not None:
            cosines = self.pg_store.similarities(vector, self.sha)
            if not cosines or not all(math.isfinite(v) for v in cosines.values()):
                raise ValueError("Published PostgreSQL index returned no usable cosine scores")
        elif np is not None:
            all_cosines = self.unit_vectors @ (np.asarray(vector, dtype=np.float32) / norm)
            cosines = {ident: float(all_cosines[i]) for ident, i in self.vector_positions.items()}
        else:
            cosines = {row.id: sum(a * b for a, b in zip(row.vector, vector)) / (row.norm * norm)
                       for row in self.by_kind["frame"] if row.vector is not None}
        keyword_scores = self.keyword_scores(query) if keyword_task is None else keyword_task.result()
        matches = []
        seen_scenes = set()
        visual = sorted(self.by_kind.get("frame", []), key=lambda row: (-cosines.get(row.id, -1), row.start_ms, row.id))
        for row in visual:
            sim = cosines.get(row.id, -1)
            if sim < FRAME_THRESHOLD or len(seen_scenes) == MAX_FRAME_SCENES:
                break
            scene = self.scene_for_frame(row)
            scene_key = scene.id if scene else (row.start_ms - int(self.meta.get("video_start_ms", 0))) // 24000
            if scene_key in seen_scenes:
                continue
            seen_scenes.add(scene_key)
            matches.append((row, {"kind": "frame", "cosine": round(sim, 5), "matching_terms": 0,
                                  "weighted_terms": 0.0, "vector": True, "keyword": False}))

        lexical = defaultdict(list)
        for ident, (count, relevance) in keyword_scores.items():
            row = self.by_id[ident]
            if count >= 2 and row.kind != "frame":
                lexical[row.kind].append((row, count, relevance))
        for kind in self.by_kind:
            top = sorted(lexical.get(kind, []), key=lambda item: (-item[2], item[0].id))[:4]
            for row, count, relevance in top:
                matches.append((row, {"kind": kind, "cosine": -1.0, "matching_terms": count,
                                      "weighted_terms": round(relevance, 3), "vector": False, "keyword": True}))
        return matches

    def near(self, center, radius=6000):
        start, end = max(0, center - radius), min(self.duration, center + radius)
        inside = [r for kind in RAW_TEXT for r in self.overlapping(kind, start, end)]
        # Return full sentence/caption rows plus immediately neighboring pieces so a
        # window boundary cannot truncate the subtitle's subject or object.
        for kind in RAW_TEXT:
            lane = self.by_kind.get(kind, [])
            active = [r for r in inside if r.kind == kind]
            if not active:
                continue
            first, last = min(r.start_ms for r in active), max(r.end_ms for r in active)
            before = [r for r in lane if r.start_ms < first and first - r.end_ms <= 2200]
            after = [r for r in lane if r.start_ms >= last and r.start_ms - last <= 2200]
            if before:
                inside.append(before[-1])
            if after:
                inside.append(after[0])
        inside.extend(self.overlapping("frame", start, end))
        return sorted({r.id: r for r in inside}.values(), key=lambda r: (r.start_ms, r.end_ms, r.id))

    def center(self, ref, hint, at):
        if isinstance(at, (int, float)) and ref.start_ms - 1000 <= at <= ref.end_ms + 1000:
            return max(0, min(self.duration - 1, round(at)))
        candidates = [r for r in self.raw if r.start_ms < ref.end_ms + 1500 and r.end_ms >= ref.start_ms - 1500]
        words = terms(hint)
        if candidates and words:
            row = max(candidates, key=lambda r: (sum(self.idf.get(t, 1) for t in sorted(words & r.words)), -abs(r.mid - ref.mid)))
            if words & row.words:
                return row.mid
        return ref.mid


def retrieve(index, query, embed_query):
    """Score keywords while the query embedding request is in flight."""
    begin = monotonic()
    with ThreadPoolExecutor(max_workers=1) as pool:
        keywords = pool.submit(index.keyword_scores, query)
        vector = embed_query(query)
        score_start = monotonic()
        hits = index.search(query, vector, keyword_task=keywords)
    return hits, score_start - begin, monotonic() - score_start


def context_sources(hits, index):
    ranked = sorted(hits, key=lambda hit: (
        -(hit[1]["vector"] + hit[1]["keyword"]), -hit[1]["weighted_terms"],
        -hit[1]["cosine"], hit[0].start_ms))
    events = [row for row, _ in ranked if row.kind == "event"]
    scenes = [row for row, _ in ranked if row.kind == "scene"]
    chapters = [row for row, _ in ranked if row.kind == "chapter"]
    visual = [index.scene_for_frame(row) for row, score in hits if row.kind == "frame" and score["vector"]]
    visual = [scene for scene in visual if scene is not None]
    if not visual:
        return (scenes[:4] + events[:4] + scenes[4:] + events[4:] + chapters)[:8]
    combined = scenes[:3] + events[:2] + visual + scenes[3:] + events[2:] + chapters
    return list({row.id: row for row in combined if row is not None}.values())[:8]


def focused_text(text, query, limit):
    if len(text) <= limit:
        return text
    pieces = [m.group(0) for m in re.finditer(r"[^。！？\n；]{1,220}[。！？；]?", text)]
    wanted = terms(query)
    best = sorted(range(len(pieces)), key=lambda i: (-len(wanted & terms(pieces[i])), i))
    selected = []
    used = 0
    for i in best:
        if used + len(pieces[i]) <= limit:
            selected.append(i)
            used += len(pieces[i])
    return " … ".join(pieces[i] for i in sorted(selected)) or text[:limit]


def ffmpeg():
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def extract_media(original, directory, start, end, mode, frame_rows=()):
    directory.mkdir(exist_ok=True, parents=True)
    binary = ffmpeg()

    def extract(name, args):
        target = directory / name
        if not target.is_file() or target.stat().st_size == 0:
            subprocess.run([binary, "-y", "-v", "error", "-nostdin", "-threads", "1", *args, str(target)],
                           check=True, capture_output=True, timeout=45)
        if not target.is_file() or target.stat().st_size == 0:
            raise ValueError(f"Original film has no readable {target.suffix} at the requested time")
        return target

    inputs = ["-ss", f"{start / 1000:.3f}", "-i", str(original), "-t", f"{(end - start) / 1000:.3f}"]
    if mode == "frames":
        indexed = [r for r in frame_rows if start <= r.start_ms < end and r.asset_path and Path(r.asset_path).is_file()]
        chosen, times = {}, []
        for goal in range(start, end, FRAME_SPACING):
            nearby = [r for r in indexed if r.start_ms not in times and abs(r.start_ms - goal) <= FRAME_SPACING // 2]
            if nearby:
                frame = min(nearby, key=lambda r: (abs(r.start_ms - goal), r.start_ms))
                chosen[frame.start_ms] = Path(frame.asset_path)
                times.append(frame.start_ms)
            else:
                times.append(goal)

        def extract_frame(t):
            return extract(f"{t:09d}.jpg", ["-ss", f"{t / 1000:.3f}", "-i", str(original), "-frames:v", "1",
                           "-vf", "scale='min(768,iw)':-2", "-q:v", "3"])

        missing = [t for t in times if t not in chosen]
        if len(missing) > 1:
            with ThreadPoolExecutor(max_workers=min(3, len(missing))) as pool:
                chosen.update(zip(missing, pool.map(extract_frame, missing)))
        elif missing:
            chosen[missing[0]] = extract_frame(missing[0])
        return {"images": [chosen[t] for t in times]}, times
    if mode == "audio":
        wav = extract(f"{start:09d}-{end:09d}.mp3", [*inputs, "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k"])
        return {"audio": wav}, []
    clip = extract(f"{start:09d}-{end:09d}.mp4", [*inputs, "-map", "0:v:0", "-map", "0:a:0?", "-vf",
                   "fps=6,scale='min(768,iw)':-2", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
                   "-c:a", "aac", "-ac", "1", "-b:a", "48k", "-movflags", "+faststart"])
    return {"video": clip}, []


def review_targets(index, entries, targets):
    """Group targets by the actual media interval so concurrent readers never share an output."""
    specs = {}
    for target in targets:
        hint = str(target.get("hint", ""))
        center = index.center(entries[target["ref"]], hint, target.get("at_ms"))
        mode = target.get("mode")
        if mode not in {"frames", "audio", "video"}:
            mode = "video" if entries[target["ref"]].kind == "clip" else "frames"
        left = min(max(0, center - 6000), max(0, index.duration - 12000))
        right = min(index.duration, left + 12000)
        if mode in {"frames", "video"}:
            left = max(left, int(index.meta.get("video_start_ms", 0)))
            right = min(right, int(index.meta.get("video_end_ms", index.duration)))
        key = (left, right, mode)
        if key in specs:
            specs[key]["hint"] += "；" + hint
        else:
            specs[key] = {**target, "hint": hint, "mode": mode, "left": left, "right": right}
    return list(specs.values())


def explicit_time(question):
    matches = re.findall(r"(?<!\d)(?:(\d{1,2})[:：])?(\d{1,3})\s*[:：]\s*([0-5]\d)(?:[.,](\d{1,3}))?(?!\d)", question)
    return [(int(h or 0) * 3600 + int(m) * 60 + int(s)) * 1000 + int(ms.ljust(3, "0"))
            for h, m, s, ms in matches[:3]]


class InvestigationState(TypedDict, total=False):
    round: int
    action: str
    queries: list[str]
    targets: list[dict]
    stop: str
    result: dict


def run(db_path, media_path, question, model, output_dir, provider, *, gate_model=None, pg_store=None, anchor_question=None, require_visual=False, require_audio=False, scope="whole", review_model=None):
    """Run one independent question; write an audit trail and the original answer."""
    started = monotonic()
    review_model = review_model or "doubao-seed-2.1-lite"
    production = gate_model == PLAYBACK_GATE_MODEL and model in (PLAYBACK_FINAL_MODEL, "doubao-seed-2.0-mini")
    synthesis_effort = final_effort(model, gate_model)
    mixed_judgment = model == "doubao-seed-2.0-mini" and gate_model == "glm-5.4"
    default_comparison = model == gate_model and model in TEXT_COMPARISONS
    if not (production or mixed_judgment or default_comparison):
        raise ValueError("剧情服务的证据判断与最终生成配置不匹配")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    index = Index(db_path, media_path, pg_store=pg_store)
    entries, row_refs, origins, trace, timings = {}, {}, defaultdict(list), [], Counter()
    timings["index_seconds"] = monotonic() - started
    searches, local_reads, reviews, queries_seen = 0, set(), 0, set()
    exhausted, new_clues = set(), set()
    review_attempted = False
    current_question = anchor_question or question
    user_times = [t for t in dict.fromkeys(explicit_time(current_question)) if 0 <= t < index.duration]
    current_claims, gap = [], ""

    def log(stage, **details):
        trace.append({"stage": stage, "at_seconds": round(monotonic() - started, 3), **details})
        save(output / "trace.json", trace)

    def remember(row, origin):
        if row.id not in row_refs:
            ref = f"E{len(row_refs) + 1}"
            row_refs[row.id] = ref
            entries[ref] = row
        ref = row_refs[row.id]
        if origin not in origins[ref]:
            origins[ref].append(origin)
        return ref

    def dump():
        save(output / "evidence-cache.json", {k: {"id": r.id, "kind": r.kind, "start_ms": r.start_ms,
             "end_ms": r.end_ms, "body": r.body, "source": r.source, "asset_path": r.asset_path,
             "origins": origins[k]} for k, r in entries.items()})

    def search(raw_queries, phase):
        unique = []
        for q in raw_queries:
            key = normalized(q)
            if key and key not in queries_seen:
                queries_seen.add(key)
                unique.append(q)
        if not unique:
            return 0
        begin = monotonic()

        batches = []
        with ThreadPoolExecutor(max_workers=len(unique)) as pool:
            futures = [(q, pool.submit(retrieve, index, q, provider.embed_query)) for q in unique]
            for q,future in futures:
                try:
                    batches.append((q,future.result()))
                except (ArkError, OSError) as exc:
                    if phase == "initial":
                        raise
                    log("supplement_failed", query=q, error_type=type(exc).__name__)
        prior = set(entries)
        anchors = []
        for q, (batch, embed_dt, score_dt) in batches:
            timings["embedding_work_seconds"] += embed_dt
            timings["ranking_work_seconds"] += score_dt
            for row, score in batch:
                ref = remember(row, {"phase": phase, "query": q, **score})
                if row.kind not in OVERVIEW:
                    anchors.append((row, score))
            edge = index.edge_scenes(scope) if phase == "initial" and scope != "whole" else []
            for row in edge:
                remember(row, {"phase": "requested_scene"})
            context = context_sources(batch, index)
            parents = list({row.id: row for row in edge + [row for row, _ in batch] + context}.values())
            links = index.source_links(parents)
            for parent in parents:
                anchor = remember(parent, {"phase": "scene_context"}) if parent.id not in row_refs else row_refs[parent.id]
                for source in index.related_evidence(parent, links):
                    remember(source, {"phase": "retrieved_interval", "anchor": anchor})
            direct_parents = list({row.id: row for row in edge + context if row.kind != "chapter"}.values())
            for parent, sources in index.linked_dialogue(direct_parents, q, links=links).items():
                for source in sources:
                    remember(source, {"phase": "linked_dialogue", "anchor": row_refs[parent]})
            log("retrieval_hits", phase=phase, query=q, total=len(batch),
                embedding_seconds=round(embed_dt, 3), rank_seconds=round(score_dt, 3),
                vector=sum(s["vector"] for _, s in batch), keyword=sum(s["keyword"] for _, s in batch))
        temporal_start = monotonic()
        centers = list(user_times) if phase == "initial" else []
        def anchor_rank(anchor):
            row, score = anchor
            frame = row.kind == "frame"
            strength = score["cosine"] if frame else score["weighted_terms"]
            return (frame != require_visual, -strength, row.start_ms, row.id)

        for row, _ in sorted(anchors, key=anchor_rank):
            if len(centers) >= 3:
                break
            if all(abs(row.mid - t) >= 12000 for t in centers):
                centers.append(row.mid)
        for t in centers:
            for row in index.near(t):
                remember(row, {"phase": "timeline", "center_ms": t})
        timings["initial_timeline_work_seconds"] += monotonic() - temporal_start
        dt = monotonic() - begin
        timings["search_seconds"] += dt
        added = set(entries) - prior
        new_clues.clear()
        new_clues.update(ref for ref in added if entries[ref].body)
        log("search_finished", phase=phase, queries=unique, centers_ms=centers, added=len(added), seconds=round(dt, 3))
        dump()
        return len(added)

    def pack(focus, limit, text_only=False):
        cited = {ref for claim in current_claims for ref in claim.get("refs", [])}
        words = terms(focus)
        ranked = sorted(entries.items(), key=lambda item: (
            item[0] in cited, item[1].kind == "observation",
            any(o.get("phase") == "requested_scene" for o in origins[item[0]]),
            any(o.get("phase") == "local_focus" for o in origins[item[0]]),
            any(o.get("phase") == "linked_dialogue" for o in origins[item[0]]),
            any(o.get("phase") == "local" for o in origins[item[0]]),
            "复听" in item[1].source,
            item[1].kind in DIRECT, len(words & item[1].words)), reverse=True)
        # Reserve space for coarse leads so a raw-text-heavy search can still drill into another scene.
        overviews = [(k, r) for k, r in ranked if r.kind in OVERVIEW]
        remaining = [(k, r) for k, r in ranked if r.kind not in OVERVIEW]
        if require_visual and not text_only:
            # Leave the highest-ranked frame anchors visible even when nearby dialogue fills the prompt.
            frame_hits = [(ref, row) for ref, row in remaining if row.kind == "frame"
                          and any(origin.get("vector") for origin in origins[ref])]
            frame_hits.sort(key=lambda item: -max(origin.get("cosine", -1) for origin in origins[item[0]]))
            head = {ref for ref, _ in frame_hits[:MAX_FRAME_SCENES]}
            remaining = frame_hits[:MAX_FRAME_SCENES] + [(ref, row) for ref, row in remaining if ref not in head]
        remaining = overviews[:4] + remaining + overviews[4:]
        lines, seen_text, used = [], set(), 0
        for ref, r in remaining:
            if text_only and r.kind not in RAW_TEXT and not (r.kind == "clip" and r.body):
                continue
            if not r.body and r.kind not in {"clip","frame"}:
                continue
            duplicate = (r.kind, r.start_ms, r.end_ms, r.source, r.body)
            if duplicate in seen_text:
                continue
            seen_text.add(duplicate)
            snippet = focused_text(r.body, focus, 1150 if r.kind in OVERVIEW else 700)
            if r.kind == "asr":
                label = "已复听原声" if "复听" in r.source else "原声自动转写"
            else:
                label = {"subtitle": "画面字幕OCR", "clip": "短片附同期转写", "event": "生成的事件提要",
                         "scene": "生成的场景提要", "chapter": "生成的章节提要", "frame": "原画帧",
                         "observation": "本次原片核验"}.get(r.kind, r.kind)
            line = f"{ref} [{r.start_ms},{r.end_ms}] {r.kind}（{label}）{snippet or '原画素材，可按时码核验；尚未在线查看'}"
            if used + len(line) <= limit:
                lines.append(line)
                used += len(line)
        return "\n".join(lines)

    def model_call(name, prompt, stage, low, **media):
        begin = monotonic()
        rep = provider.chat(name, prompt, stage=stage, low=low, **media)
        if not rep.get("text", "").strip():
            raise ValueError(f"{stage} received an empty response")
        return rep, monotonic() - begin

    def local_target(ref, hint, at):
        row = entries[ref]
        center = index.center(row, hint, at)
        begin = monotonic()
        rows = index.near(center, radius=8000)
        words = terms(hint)
        matching = [r for r in rows if r.kind in RAW_TEXT and words & r.words]
        matching.sort(key=lambda r: (-sum(index.idf[t] for t in sorted(words & r.words)), abs(r.mid - center), r.id))
        focus_ids = {r.id for r in matching[:3]}
        # A distinct aspect of an already-read turn can target a different original line.
        key = (center // 500, tuple(sorted(focus_ids)))
        if key in local_reads:
            return False
        local_reads.add(key)
        before = set(entries)
        promoted = []
        for r in rows:
            orig = origins.get(row_refs.get(r.id), [])
            phase = "local_focus" if r.id in focus_ids else "local"
            if r.body and not any(o.get("phase") == phase or (phase == "local" and o.get("phase") == "local_focus") for o in orig):
                promoted.append(r)
            remember(r, {"phase": phase, "anchor": ref, "center_ms": center, "hint": hint})
        timings["local_seconds"] += monotonic() - begin
        added = set(entries) - before
        focused = [row_refs[r.id] for r in promoted]
        new_clues.update(ref for ref in added | set(focused) if entries[ref].body)
        log("local", anchor=ref, focus=hint, center_ms=center, returned=[row_refs[r.id] for r in rows],
            promoted=focused, added=len(added))
        return bool(added or promoted)

    def review_one(target):
        left, right, mode = target["left"], target["right"], target["mode"]
        if right <= left:
            raise ValueError("该时间段只有音轨")
        target_dir = output / "original-media" / f"{target['ref']}-{left}-{right}-{mode}"
        if mode == "audio" and index.meta.get("has_audio") == "0":
            observation = Row(f"silent-{left}-{right}", "observation", left, right,
                              "原片没有音轨。", "", "原片流信息", set())
            return observation, {"mode": mode, "left": left, "right": right, "media": []}
        media, times = extract_media(index.media, target_dir, left, right, mode, index.by_kind.get("frame", []))
        prompt = (f"问题：{question}\n核验疑点：{target.get('hint') or gap}。"
                  f"本段原片绝对时间为 {left}–{right} 毫秒。按时间顺序记录可核实的原话或动作，分清行动人、对象、代词、否定和转述。"
                  "证据不足处保留未知；不可从画外声音单独推定说话人身份。只输出简短的核验记录。")
        if times:
            prompt += f"各张图片的原片时码（毫秒）：{times}。请连读相邻画面可见的字幕。"
        rep, dt = model_call(review_model, prompt, "source_review", True, **media)
        source = f"{mode}:{rep.get('request_id','')}"
        obs = Row(f"original-{left}-{right}-{mode}", "observation", left, right, rep["text"], str(target_dir), source, terms(rep["text"]))
        return obs, {"mode": mode, "left": left, "right": right, "anchor": target["ref"],
                     "media": [str(x) for x in media["images"]] if times else [str(next(iter(media.values())))],
                     "frame_times_ms": times,
                     "request_id": rep.get("request_id"), "model": rep.get("model", review_model), "seconds": round(dt, 3)}

    save(output / "manifest.json", {"question": question, "model": model, "gate_model": gate_model,
         "database": str(index.path), "media": str(index.media), "source_sha256": index.sha, "duration_ms": index.duration,
         "retrieval_backend": "PostgreSQL + pgvector" if pg_store is not None else "SQLite",
         "frame_threshold": FRAME_THRESHOLD, "soft_supplemental_rounds": SOFT_SEARCH_ROUNDS, "max_supplemental_rounds": MAX_SEARCH_ROUNDS,
         "final_effort": synthesis_effort, "index_rows": len(index.rows)})
    def initial_search(_state):
        search([current_question], "initial")
        return {"round": 0, "stop": "decision_limit"}

    def list_field(obj, field):
        value = obj.get(field)
        return value if isinstance(value, list) else []

    def judge(state):
        nonlocal gap, current_claims, require_visual, require_audio
        decision_number = state["round"] + 1
        allowed = ["answer", "partial"]
        if searches < MAX_SEARCH_ROUNDS and "search" not in exhausted and (searches < SOFT_SEARCH_ROUNDS or new_clues):
            allowed.append("search")
        if entries:
            if "local" not in exhausted:
                allowed.append("local")
            if not review_attempted and "review" not in exhausted:
                allowed.append("review")
        prompt = f"""你是影片证据核验助手。原题：{question}
仅依据材料逐项判断观众所问的关键事实。区分外部事件、当事人自身可见的选择、事后表现，区分谁在转述、谁行动、为谁、向谁、意愿或已经发生。直接原话和帧优先，场景与章摘要用于定位，来源相同的摘要不能互相证实。不要填写题面以外臆测的原因或原话。
从当事人的原话和实际行动推出的原因可以标为 inferred，并列出支持推断的全部来源。判断为什么变化时，分清起初态度、能解释变化的行动或对话、结果的旁证。用画面字幕和已复听原声确认相冲突的词句。
关键原因已有直接或推断依据时选 answer，顺带缺失的细节不用补查。材料只有章节或半句但已知时段时优先 local 并指出原词或线索；仍缺另一场关键事件时选 search，以 1–2 个具体疑问补搜。已定位但人物、动作、听词或相邻画面仍难辨时选 review，按需要选 frames、video 或 audio。连续动作或先后顺序用 video 核对。剩下的依据可回答部分问题时选 partial，保留全部有依据的要点。
返回单个 JSON，action 只能取 {allowed}。格式：{{"action":"answer","claims":[{{"item":"该要点对原题的意义","status":"direct","refs":["E1"]}}],"gap":"未解决的具体疑点，或可作答理由","queries":[],"targets":[{{"ref":"E1","hint":"要核实的具体线索","at_ms":null,"mode":"frames"}}]}}。status 三选一：direct、inferred、missing。refs 与 targets 只使用材料里已有的 E 编号。at_ms 仅在证据支持精确时间时填原片毫秒，宽区间可留空。第二轮后只有取得关联新线索才可开启额外补搜。
同时提供 basis 字段。需看现场填 visual，须听辨声音本身填 audio，常规剧情和原话内容填 dialogue。
路由提示：须看原画={require_visual}，须听原声={require_audio}。证据仍须自行核实。
额外填写 gap_priority（critical、optional 或 none）。若疑点可能改变核心结论，给出针对性的查证动作及对应 targets 或 queries；可定位且必须辨别原话或动作时优先 review。缺少旁枝细节可直接回答。
已有补搜 {searches} 轮，通常到两轮就检查是否有清晰的新线索。历史查询：{sorted(queries_seen)}。已做的局部查证：{sorted(local_reads)}。已回看片段数：{reviews}。上轮意见：{gap}
证据按原片绝对毫秒标注：
{pack(question + " " + gap, 14500)}"""
        rep, dt = model_call(gate_model, prompt, "gate", not default_comparison)
        timings["gate_seconds"] += dt
        try:
            decision = json_object(rep["text"])
            if decision.get("action") not in allowed:
                raise ValueError("Action unavailable")
        except ValueError:
            retry, rt = model_call(gate_model, prompt + "\n上一次回复格式或动作无效。请只返回所列 JSON。", "gate_format_retry", not default_comparison)
            timings["gate_seconds"] += rt
            try:
                decision = json_object(retry["text"])
                if decision.get("action") not in allowed:
                    raise ValueError("Illegal gate action")
            except ValueError:
                gap = "证据判断未能给出有效的后续动作，部分要点尚待确认。"
                log("gate_format_exhausted", request_id=retry.get("request_id"))
                return {"round": decision_number, "action": "partial", "stop": "partial"}
            log("gate_format_retry", original_request=rep.get("request_id"), request_id=retry.get("request_id"))
            rep = retry
        action = decision["action"]
        require_visual = require_visual or decision.get("basis") == "visual"
        require_audio = require_audio or decision.get("basis") == "audio"
        current_claims = [{"item": str(c.get("item", "")), "status": str(c.get("status", "missing")),
                           "refs": [r for r in list_field(c,"refs") if isinstance(r, str) and r in entries]}
                          for c in list_field(decision,"claims") if isinstance(c, dict)]
        gap = str(decision.get("gap", ""))
        targets = [t for t in list_field(decision,"targets") if isinstance(t, dict) and isinstance(t.get("ref"),str)
                   and t["ref"] in entries][:MAX_REVIEW_WINDOWS]
        qs = [q.strip() for q in list_field(decision,"queries") if isinstance(q, str) and q.strip()][:2]
        # Do not finalize on chapter/scene paraphrases or on an uninspected frame alone.
        # Expand their actual source interval whenever the decision gives us a valid anchor.
        if action in {"partial", "answer"} and decision.get("gap_priority") == "critical":
            if targets and "review" in allowed and any(t.get("mode") in {"audio","video","frames"} for t in targets):
                action = "review"
            elif targets and "local" in allowed:
                action = "local"
            elif qs and "search" in allowed:
                action = "search"

        if (require_visual or require_audio) and "review" in allowed:
            if action in {"answer", "partial"} or decision_number == 8:
                if not targets:
                    anchors = [r for c in current_claims for r in c["refs"]]
                    if user_times and entries:
                        anchors = [min(entries, key=lambda r: abs(entries[r].mid-user_times[0]))]
                    elif require_visual and not anchors:
                        visual_hits = [(origin["cosine"], ref) for ref, row in entries.items() if row.kind == "frame"
                                       for origin in origins[ref] if origin.get("vector")]
                        if visual_hits:
                            anchors = [max(visual_hits, key=lambda hit: hit[0])[1]]
                    if not anchors:
                        anchors = [ref for ref, row in entries.items() if row.kind in {"clip","scene","frame","asr","subtitle"}]
                    if anchors:
                        targets = [{"ref": anchors[0], "hint": current_question,
                                    "at_ms": user_times[0] if user_times else None}]
                if targets:
                    action = "review"
            if action == "review" and targets:
                if require_audio and all(t.get("mode") != "audio" for t in targets):
                    # Independent audio review preserves tone even when the service decodes silent video frames.
                    first = {**targets[0], "mode": "audio"}
                    visual = next((t for t in targets if t.get("mode") in {"video", "frames"}), None)
                    targets = [first, visual or {**targets[0], "mode": "video"}] if require_visual else [first, *targets[1:]]
                if require_visual and not any(t.get("mode") in {"video","frames"} for t in targets):
                    if require_audio:
                        targets = [targets[0], {**targets[0], "mode": "frames"}]
                    else:
                        targets[0] = {**targets[0], "mode": "frames"}
        if action == "answer":
            weak = [c for c in current_claims if c["status"] not in {"direct", "inferred"} or not any(
                entries[r].kind in DIRECT or (entries[r].kind == "clip" and entries[r].body) for r in c["refs"])]
            anchors = [{"ref": c["refs"][0], "hint": c["item"]} for c in weak if c["refs"]]
            if anchors and "local" in allowed:
                action, targets = "local", anchors[:2]
            elif weak and "search" in allowed and any(c["item"] and normalized(c["item"]) not in queries_seen for c in weak):
                action, qs = "search", [c["item"] for c in weak if c["item"]][:2]
            elif weak or not current_claims:
                action = "partial"
                gap += "（部分要点没有可追溯的原始依据。）"
        log("gate", n=decision_number, requested=decision["action"], action=action, gap=gap, claims=current_claims,
            allowed=allowed, queries=qs, targets=targets, usage=rep.get("usage", {}),
            model=rep.get("model", gate_model), request_id=rep.get("request_id"), seconds=round(dt, 3))
        return {"round": decision_number, "action": action, "targets": targets, "queries": qs,
                "stop": action if action in {"answer", "partial"} else "decision_limit"}

    def supplemental(state):
        nonlocal gap, searches
        qs, targets = state["queries"], state["targets"]
        if searches >= SOFT_SEARCH_ROUNDS:
            cited = {ref for c in current_claims for ref in c["refs"]} | {t["ref"] for t in targets}
            qs = [q for q in qs if cited & new_clues or any(terms(q) & entries[r].words for r in new_clues)]
        if not qs or all(normalized(q) in queries_seen for q in qs):
            exhausted.add("search")
            gap += "（当前线索没有产生新查询，请选择其他查证方式或说明剩余缺口。）"
            return {}
        searches += 1
        added = search(qs, f"supplement_{searches}")
        if added:
            exhausted.clear()
        else:
            gap += "（此次查询没有新增条目，请检查已有证据或改用可定位的核验。）"
        return {}

    def local_read(state):
        nonlocal gap
        targets = state["targets"]
        expanded = [local_target(t["ref"], str(t.get("hint", "")) or gap, t.get("at_ms")) for t in targets]
        if any(expanded):
            exhausted.clear()
        else:
            exhausted.add("local")
            gap += "（局部范围未增加可用话轮，请换证据来源或说明缺口。）"
        dump()
        return {}

    def original_review(state):
        nonlocal gap, reviews, review_attempted
        targets = state["targets"]
        if not targets:
            exhausted.add("review")
            gap += "（本次没有可定位的原片时段，可先补搜。）"
            return {}
        targets = review_targets(index, entries, targets)
        begin = monotonic()
        review_attempted = True
        observations = []
        with ThreadPoolExecutor(max_workers=len(targets)) as pool:
            futures = [(target,pool.submit(review_one,target)) for target in targets]
            for target,future in futures:
                try:
                    observations.append(future.result())
                except (ArkError,OSError,subprocess.SubprocessError,ValueError) as exc:
                    gap += "（一个原片窗口未完成核验。）"
                    log("review_failed", ref=target.get("ref"), error_type=type(exc).__name__)
        for obs, details in observations:
            ref = remember(obs, {"phase": "review"})
            new_clues.add(ref)
            log("source_review", ref=ref, **details)
        exhausted.clear()
        reviews += len(observations)
        timings["review_seconds"] += monotonic() - begin
        dump()
        return {}

    def synthesize(state):
        stop = state["stop"]
        visual_refs = [ref for ref,row in entries.items() if row.kind=="observation" and
                       row.source.startswith(("frames:", "video:"))]
        audio_refs = [ref for ref, row in entries.items() if row.kind == "observation"
                      and (row.source.startswith("audio:") or row.source == "原片流信息")]
        text_only = (require_visual and not visual_refs) or (require_audio and not audio_refs)
        if text_only:
            stop = "partial"
        direct_refs = {ref for ref, row in entries.items()
                       if row.kind in (RAW_TEXT if text_only else DIRECT) or (row.kind == "clip" and row.body)}
        supported_claims = [
            {**claim, "refs": [ref for ref in claim["refs"] if ref in direct_refs]}
            for claim in current_claims if claim["status"] in {"direct", "inferred"}
            and claim["item"] and direct_refs.intersection(claim["refs"])
        ]
        claims = json.dumps(supported_claims, ensure_ascii=False)
        visual_instruction = ("这一轮只基于原话或同期文字回答可解释的部分，略过需要听辨声音或看画面才能确定的细节。"
                              if text_only else f"已核验的原画记录：{visual_refs}；原声记录：{audio_refs}。回答视觉细节时优先引用这些记录。")
        prompt = f"""{VIEWER_STYLE}
{viewer_language(current_question)}
回答刚看过该影片的观众：{question}
只用有原话、带对白的短片或原片核验记录支持的事实和推断。完整话轮优先于场景摘要。返回单个包含 answer_parts 的 JSON 对象。
{visual_instruction}
把能回答本轮问题的要点写成连贯正文，先写最能解释原因的证据，再接上推断。把原句或短动作绑定到它的来源，关联缺口不写进答复。
已找到可用于回答的要点：{claims}
确无相关依据时，answer_parts 返回空数组。
原片绝对毫秒的证据：
{pack(current_question, 24000, text_only=text_only)}"""
        final_start = monotonic()
        try:
            final, dt = model_call(model, prompt, "final", False, synthesis_effort=synthesis_effort)
        except ArkError as exc:
            if exc.code != "Incomplete" or not supported_claims:
                raise
            final = {"text": '{"answer_parts":[]}', "request_id": exc.request_id,
                     "finish_reason": "incomplete", "model": model}
            dt = monotonic() - final_start
        save(output/"final-response.json", final)
        valid_response = True
        try:
            response = json_object(final["text"], reject_arrays=True)
            answer, refs, links = read_answer(response, direct_refs=direct_refs)
            if not isinstance(answer,str) or not isinstance(refs,list):
                raise ValueError("缺少正文")
            if answer.strip() and not matches_viewer_language(current_question, answer):
                raise ValueError("答复语言与本轮问题不一致")
        except (KeyError, ValueError) as exc:
            log("invalid_final_response", reason=str(exc))
            valid_response = False
            refs, links = [], []
            answer = "这次回答的格式出了问题，没能完整显示。请再试一次。"
        valid_refs = [ref for ref in refs if isinstance(ref,str) and ref in direct_refs]
        if not valid_refs:
            grounded = [claim for claim in supported_claims if
                        matches_viewer_language(current_question, claim["item"])]
            if grounded:
                answer = "".join(
                    ("从这些情节来看，" if claim["status"] == "inferred" else "")
                    + clean_prose(claim["item"]).strip().rstrip("，。；.!?") + "。"
                    for claim in grounded
                )
                valid_refs = list(dict.fromkeys(ref for claim in grounded for ref in claim["refs"]))
                links = []
                log("grounded_answer_recovered", refs=valid_refs)
            elif valid_response:
                answer = "我暂时没找到能回答这道问题的片段。"
                links = []
        timings["final_seconds"] = dt
        log("final", model=final.get("model", model), request_id=final.get("request_id"), seconds=round(dt, 3),
            usage=final.get("usage", {}), stop=stop)
        result = {"question": question, "answer": answer, "links": links, "model": final.get("model", model),
                  "request_id": final.get("request_id"), "source_sha256": index.sha, "gate_model": gate_model,
                  "retrieval_backend": "PostgreSQL + pgvector" if pg_store is not None else "SQLite",
                  "final_input_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
                  "final_effort": synthesis_effort, "stop_reason": stop, "supplemental_rounds": searches,
                  "local_actions": len(local_reads), "verified_windows": reviews, "candidates": len(entries),
                  "citation_ranges": [{"ref":ref,"start_ms":entries[ref].start_ms,"end_ms":entries[ref].end_ms,
                                       "title":next((c["item"] for c in current_claims if ref in c["refs"]), "查看原片证据")}
                                      for ref in dict.fromkeys(valid_refs)
                                      if ref in entries and (entries[ref].kind in DIRECT or
                                                             (entries[ref].kind=="clip" and entries[ref].body))],
                  "elapsed_seconds": round(monotonic() - started, 3), "timings": {k: round(v, 3) for k,v in timings.items()}}
        if valid_response and not result["citation_ranges"] and visual_refs:
            result["citation_ranges"] = [dict(ref=r,start_ms=entries[r].start_ms,end_ms=entries[r].end_ms,
                                             title="本题已核验的原画") for r in visual_refs]
        save(output / "result.json", result)
        return {"result": result}

    graph = StateGraph(InvestigationState)
    for name, node in (("initial", initial_search), ("judge", judge), ("search", supplemental),
                       ("local", local_read), ("review", original_review), ("synthesize", synthesize)):
        graph.add_node(name, node)
    graph.add_edge(START, "initial")
    graph.add_edge("initial", "judge")
    graph.add_conditional_edges("judge", lambda state: state["action"],
                                {"answer": "synthesize", "partial": "synthesize",
                                 "search": "search", "local": "local", "review": "review"})
    for node in ("search", "local", "review"):
        graph.add_conditional_edges(node, lambda state: state["round"] < 8, {True: "judge", False: "synthesize"})
    graph.add_edge("synthesize", END)
    return graph.compile(name="evidence_investigation").invoke({"round": 0})["result"]
