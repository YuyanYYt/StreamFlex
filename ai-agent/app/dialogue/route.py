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
from .gap_checks import GapChecks
from .review_location import fallback_target, locate_review
from .evidence_context import (
    DIRECT, OVERVIEW, RAW_TEXT, SUMMARIES, cached_read_target, focused_text, merge_findings,
    normalized, original_line, pack_evidence, term_weight, terms, unread_directory, unsupported_findings,
)
from .provider import ArkError, PLAYBACK_FINAL_MODEL, PLAYBACK_GATE_MODEL, TEXT_COMPARISONS, final_effort
from .presentation import VIEWER_STYLE, clean_prose, matches_viewer_language, read_answer, retain_verified_findings, viewer_language
from .attribution import INSTRUCTIONS as ATTRIBUTION_INSTRUCTIONS
from time import monotonic
try:
    import numpy as np
except ImportError:
    np = None


FRAME_THRESHOLD = 0.30
MAX_FRAME_SCENES = 5
SOFT_SEARCH_ROUNDS = 2
MAX_SEARCH_ROUNDS = 3
MAX_REVIEW_WINDOWS = 2
FRAME_SPACING = 2000


def save(path, value):
    path = Path(path)
    staged = path.with_suffix(path.suffix + ".part")
    staged.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
    staged.replace(path)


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
            candidates = {r.id: r for r in links.get(parent.id, ()) if r.kind in RAW_TEXT and r.body}
            passage = normalized(parent.body)
            for kind in sorted(RAW_TEXT):
                for row in self.overlapping(kind, parent.start_ms, parent.end_ms):
                    if not row.body or row.id in candidates:
                        continue
                    words = normalized(row.body)
                    if row.words & focus_terms or (len(words) >= 4 and words in passage):
                        candidates[row.id] = row
            result[parent.id] = sorted(candidates.values(), key=lambda r: (r.start_ms, r.end_ms, r.id))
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
        if isinstance(at, (int, float)) and not isinstance(at, bool) and max(0, ref.start_ms - 1000) <= at <= ref.end_ms + 1000:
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


def review_targets(index, entries, targets, *, user_times=(), origins=None, question=""):
    """Group targets by the actual media interval so concurrent readers never share an output."""
    specs = {}
    assigned = set()
    def located(target):
        row = entries[target["ref"]]
        at = target.get("at_ms")
        if getattr(row, "kind", None) not in SUMMARIES:
            return False
        return isinstance(at, (int, float)) and not isinstance(at, bool) and row.start_ms <= at <= row.end_ms

    # A timed target takes precedence regardless of its position in the model's array.
    for target in sorted(targets, key=lambda t: not located(t)):
        hint = str(target.get("hint", ""))
        row = entries[target["ref"]]
        mode = target.get("mode")
        if mode not in ("frames", "audio", "video"):
            mode = "video" if row.kind == "clip" else "frames"
        at = target.get("at_ms")
        if getattr(row,"kind",None) in SUMMARIES and row.end_ms-row.start_ms>12000:
            explicit = [t for t in user_times if row.start_ms - 1000 <= t <= row.end_ms + 1000]
            if located(target) and (explicit or at not in (row.start_ms, row.end_ms)):
                nearest = min(explicit, key=lambda t: abs(t - at), default=None)
                center = nearest if nearest is not None and abs(nearest - at) <= 6000 else round(at)
                assigned.add((center, mode))
            elif explicit:
                center = next((t for t in explicit if (t, mode) not in assigned), explicit[0])
                assigned.add((center, mode))
            else:
                frame_scenes = [entries[r] for r,history in (origins or {}).items()
                                if r in entries and any(o.get("phase")=="frame_scene" for o in history)]
                center = locate_review(index,row,hint,mode,frame_scenes=frame_scenes,question=question)
                if center is None:
                    continue
        else:
            center = index.center(row,hint,at)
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


def source_observation(index, output, provider, model, question, target, *, gap=""):
    """Read one located original-media window using the existing verification model."""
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
    begin = monotonic()
    reply = provider.chat(model, prompt, stage="source_review", low=True, **media)
    body = reply.get("text", "")
    if not body.strip():
        raise ValueError("source_review received an empty response")
    duration = monotonic() - begin
    source = f"{mode}:{reply.get('request_id','')}"
    observation = Row(f"original-{left}-{right}-{mode}", "observation", left, right, body,
                      str(target_dir), source, terms(body))
    return observation, {"mode": mode, "left": left, "right": right, "anchor": target["ref"],
                         "media": [str(x) for x in media["images"]] if times else [str(next(iter(media.values())))],
                         "frame_times_ms": times, "request_id": reply.get("request_id"),
                         "model": reply.get("model", model), "seconds": round(duration, 3)}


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


def run(db_path, media_path, question, model, output_dir, provider, *, gate_model=None, pg_store=None, anchor_question=None, require_visual=False, require_audio=False, scope="whole", review_model=None, source_handoff=None):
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
    gap_checks = GapChecks()
    seen_material, requested_material = set(), {}
    directory = {}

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
            visual_context = []
            for row, score in batch:
                if row.kind == "frame" and score["vector"]:
                    scene = index.scene_for_frame(row)
                    if scene is not None:
                        visual_context.append(scene)
                        remember(scene, {"phase":"frame_scene","anchor":row_refs[row.id],"cosine":score["cosine"]})
            parents = list({row.id: row for row in edge + [row for row, _ in batch] + context + visual_context}.values())
            links = index.source_links(parents)
            for parent in parents:
                anchor = remember(parent, {"phase": "scene_context"}) if parent.id not in row_refs else row_refs[parent.id]
                for source in index.related_evidence(parent, links):
                    remember(source, {"phase": "retrieved_interval", "anchor": anchor})
            direct_parents = [parent for parent in parents if parent.kind in SUMMARIES]
            for parent, sources in index.linked_dialogue(direct_parents, q, links=links).items():
                for source in sources:
                    remember(source, {"phase": "linked_dialogue", "anchor": row_refs[parent]})
            # A matching two-second clip or clipped caption often starts in the middle of a reply.
            # Use the existing local read width and keep complete source rows crossing its boundary.
            for row, score in batch:
                if (score["keyword"] and row.kind in RAW_TEXT | {"clip"}) or (score["vector"] and row.kind=="frame"):
                    for source in index.near(row.mid):
                        if source.kind in RAW_TEXT:
                            remember(source, {"phase": "hit_turn", "anchor": row_refs[row.id]})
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

    transferred = []
    for ident, source in (source_handoff or {}).items():
        row = source if source.kind == "observation" else index.by_id.get(ident)
        if row is not None:
            transferred.append(remember(row, {"phase": "three_valves_source"}))

    def pack(focus, limit, text_only=False, original_excerpts=None):
        return pack_evidence(entries, origins, focus, current_claims, limit,
                             idf=index.idf if isinstance(index.idf,dict) else {},
                             visual=require_visual, text_only=text_only, requested=[*transferred, *requested_material],
                             original_excerpts=original_excerpts)

    def model_call(name, prompt, stage, low, **media):
        begin = monotonic()
        rep = provider.chat(name, prompt, stage=stage, low=low, **media)
        if not rep.get("text", "").strip():
            raise ValueError(f"{stage} received an empty response")
        return rep, monotonic() - begin

    def local_target(ref, hint, at):
        from_directory = ref in directory
        if from_directory:
            source_ref, center = cached_read_target(entries, directory[ref], hint, at, index.idf)
        else:
            source_ref = ref
            center = index.center(entries[ref], hint, at)
        begin = monotonic()
        rows = index.near(center, radius=8000)
        words = terms(hint)
        matching = [r for r in rows if r.kind in RAW_TEXT and words & r.words]
        matching.sort(key=lambda r: (-term_weight(r.words, words, index.idf), abs(r.mid - center), r.id))
        focus_ids = {r.id for r in matching}
        # A distinct aspect of an already-read turn can target a different original line.
        key = (center // 500, source_ref, tuple(sorted(focus_ids)))
        if key in local_reads and not from_directory:
            return False
        local_reads.add(key)
        requested_material[source_ref] = None
        before = set(entries)
        promoted = []
        for r in rows:
            orig = origins.get(row_refs.get(r.id), [])
            phase = "local_focus" if r.id in focus_ids else "local"
            if r.body and not any(o.get("phase") == phase or (phase == "local" and o.get("phase") == "local_focus") for o in orig):
                promoted.append(r)
            remember(r, {"phase": phase, "anchor": ref, "center_ms": center, "hint": hint})
            if r.kind in RAW_TEXT:
                requested_material[row_refs[r.id]] = None
        timings["local_seconds"] += monotonic() - begin
        added = set(entries) - before
        focused = [row_refs[r.id] for r in promoted]
        new_clues.update(ref for ref in added | set(focused) if entries[ref].body)
        log("local", anchor=ref, focus=hint, center_ms=center, returned=[row_refs[r.id] for r in rows],
            promoted=focused, added=len(added))
        return bool(added or promoted or from_directory or entries[source_ref].kind in SUMMARIES)

    def review_one(target):
        return source_observation(index, output, provider, review_model, question, target, gap=gap)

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
        nonlocal gap, current_claims, require_visual, require_audio, directory
        decision_number = state["round"] + 1
        allowed = ["answer", "partial"]
        if searches < MAX_SEARCH_ROUNDS and "search" not in exhausted and (searches < SOFT_SEARCH_ROUNDS or new_clues):
            allowed.append("search")
        if entries:
            if "local" not in exhausted:
                allowed.append("local")
            if not review_attempted and "review" not in exhausted:
                allowed.append("review")
        context_started = monotonic()
        originals = {}
        material, submitted = pack(current_question + " " + gap, 14500, original_excerpts=originals)
        visible = set(submitted)
        seen_material.update(visible)
        # Each call receives a fresh prompt. A row shown in an earlier call can
        # still be missing from this one and must remain reachable through local.
        directory, catalogue = unread_directory(entries, visible, current_question,
                                                index.idf if isinstance(index.idf,dict) else {}, 14500)
        save(output / f"judge-{decision_number}-delivery.json", {
            "submitted": submitted, "unread": directory, "cached": len(entries),
            "material_characters": len(material), "directory_characters": len(catalogue),
            "material": material, "directory_text": catalogue,
            "material_by_kind": dict(Counter(entries[r].kind for r in submitted)),
        })
        timings["gate_context_seconds"] += monotonic() - context_started
        prior_facts = [{**c, "refs":[r for r in c["refs"] if r in visible]}
                       for c in current_claims if c["status"] in {"direct","inferred"}]
        prompt = f"""你是影片证据核验助手。原题：{question}
仅依据材料逐项判断观众所问的关键事实。区分外部事件、当事人自身可见的选择、事后表现，区分谁在转述、谁行动、为谁、向谁、意愿或已经发生。直接原话和帧优先，场景与章摘要用于定位，来源相同的摘要不能互相证实。不要填写题面以外臆测的原因或原话。
从可观察的事实合理推出的解释标为 inferred，列出支撑该推断的原始材料。先后发生的事件，需要证据支持才能连成因果。
关键原因已有直接或推断依据时选 answer，顺带缺失的细节不用补查。材料只有章节或半句但已知时段时优先 local 并指出原词或线索；仍缺另一场关键事件时选 search，以 1–2 个具体疑问补搜。已定位但人物、动作、听词或相邻画面仍难辨时选 review，按需要选 frames、video 或 audio。连续动作或先后顺序用 video 核对。剩下的依据可回答部分问题时选 partial，保留全部有依据的要点。
返回单个 JSON，action 只能取 {allowed}。格式：{{"action":"answer","claims":[{{"item":"用自然语言写一个有依据的结论","status":"direct","importance":"core","refs":["E1"]}}],"gap":"未解决的具体疑点，或可作答理由","queries":[],"targets":[{{"ref":"E1","hint":"要核实的具体线索","at_ms":null,"mode":"frames"}}]}}。status 三选一：direct、inferred、missing。论据只引用已展开的 E 编号。local 的目标也可以填写目录 P 编号。at_ms 仅在证据支持精确时间时填原片毫秒，宽区间可留空。第二轮后只有取得关联新线索才可开启额外补搜。
同时提供 basis 字段。需看现场填 visual，须听原声填 audio，音画都须核验填 audiovisual，常规剧情和原话内容填 dialogue。
路由提示：须看原画={require_visual}，须听原声={require_audio}。证据仍须自行核实。
原始材料可按相邻时码连读。保留支撑核心结论的原句、对象和必要细节。概括与原句不一致时核对原句。
同期来源有分歧且会改变核心结论时，核对前后语境，必要时听或看原片。
已核实的要点：{json.dumps(prior_facts,ensure_ascii=False)}。每个新要点用一个面向观众的完整句子概括。保留已证实结论的 key，新增事实另列；发现反证，使用原 key 并写明 correction 和可以回查的新原始依据。
逐项填写 importance。缺了就无法解释本题的独立理由填 core，可有可无的背景或旁证填 context。claims 里的 direct 和 inferred 只描述影片中的事实或推断；材料覆盖范围、仍未查到什么，放在 gap 中。
填写 gap_priority（critical、optional 或 none）。为已有解释再找例子、补齐整段经过或证实一个猜测，不构成必查条件。请先检查已给的不同时间段是否合起来足以回答。
已查问题：{json.dumps(gap_checks.history(),ensure_ascii=False)}。首次需要补查时用 issues 列出原题中相互独立的核心疑问，按顺序编号 G1、G2 等。issue 填本次查哪个。检索措辞、时段和手段可以改变，同一疑问沿用原编号。
同一疑问已经查过，只有新原话或核验记录实质改变当前结论、且仍须继续补查时，才再选 search 或 local。此时填写 change={{"issue":"对应编号","before":"原判断","after":"由新证据得出的不同判断","ref":"本次展示的新原始证据编号","quote":"该证据中的连续原文"}}，并将此依据列入核心要点。新增条数、同一句的另一份转写、重复旁证和另一处目录都不算。没有这种变化就用已掌握的事实和合理推断作答，未确认的细节省略。只有看动作或听原声才能分辨核心结论时，选 review 并给出目标，即使文字补查没有进展也须核验。
已有补搜 {searches} 轮。历史查询：{sorted(queries_seen)}。已局部补读 {len(local_reads)} 个目标，已回看片段数：{reviews}。上轮意见：{gap}
还有已检索但未展开的材料。若核心依据不足且有关时段已在下面目录，选 local，targets 的 ref 填相应的 P 编号，hint 写需要的线索。P 编号只能定位，不能引用作证据。若核心依据已足够就直接作答。
{catalogue}
证据按原片绝对毫秒标注：
{material}"""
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
        require_visual = require_visual or decision.get("basis") in ("visual", "audiovisual")
        require_audio = require_audio or decision.get("basis") in ("audio", "audiovisual")
        incoming = [{"item":str(c.get("item","")).strip(),"status":str(c.get("status","missing")),
                     "importance":"context" if c.get("importance") == "context" else "core",
                     "key":c.get("key") if isinstance(c.get("key"),str) else None,
                     "correction":c.get("correction") if isinstance(c.get("correction"),str) else "",
                     "refs":[r for r in list_field(c,"refs") if isinstance(r,str) and r in visible]}
                    for c in list_field(decision,"claims") if isinstance(c,dict) and c.get("item")]
        current_claims = merge_findings(current_claims,incoming,entries)
        gap = str(decision.get("gap", ""))
        priority = decision.get("gap_priority", "critical")
        weak = unsupported_findings(current_claims, entries, priority)
        if (action in {"local", "search"} and priority in ("none", "optional") and not weak and
                any(c.get("importance") == "core" for c in current_claims)):
            action = "answer"
        targets = [t for t in list_field(decision,"targets") if isinstance(t, dict) and isinstance(t.get("ref"),str)
                   and (t["ref"] in visible or (t["ref"] in directory and
                        (action in {"local","review"} or require_visual or require_audio)))][:MAX_REVIEW_WINDOWS]
        qs = [q.strip() for q in list_field(decision,"queries") if isinstance(q, str) and q.strip()][:2]
        # Do not finalize on chapter/scene paraphrases or on an uninspected frame alone.
        # Expand their actual source interval whenever the decision gives us a valid anchor.
        if action in {"partial", "answer"} and decision.get("gap_priority") == "critical":
            if targets and "review" in allowed and any(t.get("mode") in ("audio", "video", "frames") for t in targets):
                action = "review"
            elif targets and "local" in allowed:
                action = "local"
            elif qs and "search" in allowed:
                action = "search"

        # A read with no address or a repeat of the same query cannot add
        # material. Use a grounded address or a fresh query in this decision.
        if action == "local" and not targets:
            targets = [{"ref":c["refs"][0], "hint":c["item"]} for c in weak if c["refs"]][:MAX_REVIEW_WINDOWS]
            if not targets:
                action = "search" if "search" in allowed else "partial"
        if action == "search":
            qs = [q for q in qs if normalized(q) and normalized(q) not in queries_seen]
            if not qs and priority == "critical" and normalized(gap) and normalized(gap) not in queries_seen:
                qs = [gap]
            if not qs:
                action = "local" if targets and "local" in allowed else "partial"

        media_pending = (require_visual or require_audio) and "review" in allowed
        if action == "answer" and not media_pending:
            anchors = [{"ref": c["refs"][0], "hint": c["item"]} for c in weak if c["refs"]]
            # A ready answer may include a secondary-source detail that the gate
            # did not ground. Only force an expansion if it can show new originals.
            # An explicit critical gap or a required media inspection keeps its route.
            if (anchors and priority in ("none", "optional") and
                    all(c["status"] in {"direct", "inferred"} for c in weak) and
                    any(c not in weak and c.get("importance") == "core" for c in current_claims)):
                fresh = []
                for target in anchors:
                    center = index.center(entries[target["ref"]], target["hint"], None)
                    if any(r.kind in RAW_TEXT and row_refs.get(r.id) not in seen_material
                           for r in index.near(center, radius=8000)):
                        fresh.append(target)
                if not fresh:
                    action = "partial"
                anchors = fresh
            if anchors and "local" in allowed:
                action, targets = "local", anchors[:2]
            elif action == "answer" and weak and "search" in allowed and any(c["item"] and normalized(c["item"]) not in queries_seen for c in weak):
                action, qs = "search", [c["item"] for c in weak if c["item"]][:2]
            elif weak or not current_claims:
                action = "partial"
                gap += "（部分要点没有可追溯的原始依据。）"
        check = {}
        if action in {"local", "search"} and not (media_pending and decision_number == 8):
            check = gap_checks.check(decision, current_question, entries, originals, current_claims)
            if check["reason"] == "no_new_decisive_evidence":
                action = "partial"
                qs = []
        # A stalled text investigation can still require an actual media observation.
        if media_pending or action == "review":
            if action in {"answer", "partial", "review"} or decision_number == 8:
                resolved = []
                for target in targets:
                    if target["ref"] in directory:
                        source_ref, at = cached_read_target(entries, directory[target["ref"]],
                                                            target.get("hint") or gap, target.get("at_ms"), index.idf)
                        resolved.append({**target, "ref": source_ref, "at_ms": at})
                    elif target["ref"] in visible:
                        resolved.append(target)
                targets = resolved
                if not targets:
                    if user_times and entries:
                        targets = [
                            {"ref": min(entries, key=lambda r: abs(entries[r].mid - t)),
                             "hint": current_question, "at_ms": t}
                            for t in dict.fromkeys(user_times)
                        ][:MAX_REVIEW_WINDOWS]
                    else:
                        lead = fallback_target(entries, origins, current_claims, current_question,
                                               index.idf if isinstance(index.idf, dict) else {},
                                               audio=require_audio and not require_visual)
                        if lead:
                            targets = [lead]
                        else:
                            hits = [(o["cosine"], ref) for ref, row in entries.items() if row.kind == "frame"
                                    for o in origins[ref] if o.get("vector")]
                            ref = (max(hits)[1] if hits else next((r for r in submitted
                                   if entries[r].kind in {"clip","scene","frame","asr","subtitle"}), None))
                            if ref:
                                targets = [{"ref": ref, "hint": current_question}]
                if targets:
                    action = "review"
            if action == "review" and targets:
                if require_audio and all(t.get("mode") != "audio" for t in targets):
                    # Independent audio review preserves tone even when the service decodes silent video frames.
                    first = {**targets[0], "mode": "audio"}
                    visual = next((t for t in targets if t.get("mode") in ("video", "frames")), None)
                    targets = [first, visual or {**targets[0], "mode": "video"}] if require_visual else [first, *targets[1:]]
                if require_visual and not any(t.get("mode") in ("video", "frames") for t in targets):
                    if require_audio:
                        targets = [targets[0], {**targets[0], "mode": "frames"}]
                    else:
                        targets[0] = {**targets[0], "mode": "frames"}
        log("gate", n=decision_number, requested=decision["action"], action=action, gap=gap, gap_priority=priority, claims=current_claims,
            allowed=allowed, queries=qs, targets=targets, input_refs=submitted, gap_check=check,
            reported_change=decision.get("change"),
            input_sha256=hashlib.sha256(prompt.encode()).hexdigest(), usage=rep.get("usage", {}),
            model=rep.get("model", gate_model), request_id=rep.get("request_id"), seconds=round(dt, 3))
        stop = action if action in {"answer", "partial"} else "decision_limit"
        if action == "partial" and check.get("reason") == "no_new_decisive_evidence":
            stop = "no_new_decisive_evidence"
        return {"round": decision_number, "action": action, "targets": targets, "queries": qs, "stop": stop}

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
        requested_material.clear()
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
        targets = review_targets(index, entries, targets, user_times=user_times, origins=origins, question=current_question)
        if not targets:
            exhausted.add("review")
            gap += "（宽时段内暂未定位到匹配的具体动作，请用已有原句或补查词定位。）"
            return {}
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
        context_started = monotonic()
        material, submitted = pack(current_question, 24000, text_only=text_only)
        save(output / "final-delivery.json", {"submitted": submitted, "cached": len(entries), "material": material,
             "material_characters": len(material), "material_by_kind": dict(Counter(entries[r].kind for r in submitted))})
        timings["final_context_seconds"] += monotonic() - context_started
        direct_refs = {ref for ref in submitted if original_line(entries[ref])}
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
{ATTRIBUTION_INSTRUCTIONS}
把能回答本轮问题的要点写成连贯正文，先写最能解释原因的证据，再接上推断。把原句或短动作绑定到它的来源，关联缺口不写进答复。
逐项写出能回答本题的核心结论及依据。区分直接事实、转述和推断。上文仅用于理解指代。
若较晚的原声或屏显记录了状态变化，用它与先前事件核对后再叙述因果。
已找到可用于回答的要点：{claims}
为每个 answer_parts 片段在 findings 字段填入这段实际表述的要点 key 列表；正文之外的元数据不会展示。用原话核对前后因果后再组织正文。若另有能解释本题的原始行为或话轮，可直接写入正文并引用。
确无相关依据时，answer_parts 返回空数组。
原片绝对毫秒的证据：
{material}"""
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
            if answer.strip() and direct_refs.intersection(r for r in refs if isinstance(r, str)):
                answer, refs, links = retain_verified_findings(response, answer, refs, links, supported_claims,
                                                              entries, current_question)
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
            usage=final.get("usage", {}), stop=stop, input_refs=submitted, claims=supported_claims)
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
