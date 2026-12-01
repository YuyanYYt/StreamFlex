"""Film-scoped, evidence-first question answering over the frozen Doubao index."""

from __future__ import annotations

from array import array
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
from .provider import ArkError
from .presentation import VIEWER_STYLE, read_answer
from time import monotonic
try:
    import numpy as np
except ImportError:
    np = None


THRESHOLD = 0.70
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


def json_object(text):
    decoder = json.JSONDecoder()
    for match in re.finditer(r"\{", text):
        try:
            value, _ = decoder.raw_decode(text[match.start():])
        except ValueError:
            continue
        if isinstance(value, dict):
            return value
    raise ValueError("The evidence controller returned no JSON object")


@lru_cache(maxsize=4)
def file_sha(path, size, mtime, ctime):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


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
        def source_checksum():
            stat = self.media.stat()
            return file_sha(self.media, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)

        with ThreadPoolExecutor(max_workers=1) as pool:
            checksum = pool.submit(source_checksum)
            if pg_store is not None:
                self.meta, items = pg_store.load()
            else:
                with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
                    db.row_factory = sqlite3.Row
                    self.meta = {r[0]: r[1] for r in db.execute("SELECT key,value FROM meta")}
                    sql = "SELECT id,kind,start_ms,end_ms,body,asset_path,vector,source FROM evidence ORDER BY start_ms,end_ms,kind,id"
                    items = db.execute(sql).fetchall()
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
        self.by_kind = defaultdict(list)
        for row in self.rows:
            self.by_kind[row.kind].append(row)
        self.raw = [r for r in self.rows if r.kind in RAW_TEXT]
        vector_rows = [r for r in self.rows if r.vector is not None]
        if (pg_store is None and not vector_rows) or not self.rows:
            raise ValueError("Doubao vector index contains no vectors")
        self.vector_positions = {r.id: i for i, r in enumerate(vector_rows)}
        if np is not None and pg_store is None:
            self.unit_vectors = np.asarray([r.vector for r in vector_rows], dtype=np.float32)
            self.unit_vectors /= np.asarray([r.norm for r in vector_rows], dtype=np.float32)[:, None]
        self.df = Counter(t for r in self.rows for t in r.words)
        self.idf = {t: math.log1p(len(self.rows) / n) for t, n in self.df.items()}

    def keyword_scores(self, query):
        words = terms(query)
        scores = {}
        for row in self.rows:
            common = words & row.words
            scores[row.id] = (len(common), sum(self.idf[word] for word in sorted(common)))
        return scores

    def search(self, query, vector, *, keyword_task=None):
        if len(vector) != 2048:
            raise ValueError("Query vector is not in the 2048-dimensional index space")
        norm = math.sqrt(sum(n * n for n in vector))
        if not math.isfinite(norm) or norm == 0:
            raise ValueError("Invalid query embedding")
        if self.pg_store is not None:
            pg_scores = self.pg_store.similarities(vector, self.sha)
            if not pg_scores or not all(math.isfinite(v) for v in pg_scores.values()):
                raise ValueError("Published PostgreSQL index returned no usable cosine scores")
        elif np is not None:
            all_cosines = self.unit_vectors @ (np.asarray(vector, dtype=np.float32) / norm)
        keyword_scores = self.keyword_scores(query) if keyword_task is None else keyword_task.result()
        matches = []
        for kind, group in self.by_kind.items():
            scores = []
            for row in group:
                count, relevance = keyword_scores[row.id]
                sim = -1.0
                if self.pg_store is not None:
                    sim = pg_scores.get(row.id, -1.0)
                elif row.vector is not None:
                    if np is not None:
                        sim = float(all_cosines[self.vector_positions[row.id]])
                    else:
                        sim = sum(a * b for a, b in zip(row.vector, vector)) / (row.norm * norm)
                scores.append((row, sim, count, relevance))
            dense = sorted((r for r in scores if r[1] >= THRESHOLD), key=lambda r: (-r[1], r[0].id))[:5]
            lexical = sorted((r for r in scores if r[2] >= 2), key=lambda r: (-r[3], -r[1], r[0].id))[:4]
            ranked = {r[0].id: r for r in dense + lexical}
            dense_ids, lexical_ids = {r[0].id for r in dense}, {r[0].id for r in lexical}
            for row, sim, count, relevance in ranked.values():
                matches.append((row, {"kind": kind, "cosine": round(sim, 5), "matching_terms": count,
                                      "weighted_terms": round(relevance, 3), "vector": row.id in dense_ids,
                                      "keyword": row.id in lexical_ids}))
        return matches

    def near(self, center, radius=6000):
        start, end = max(0, center - radius), min(self.duration, center + radius)
        inside = [r for r in self.raw if r.start_ms < end and max(r.end_ms, r.start_ms + 1) > start]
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
        inside.extend(r for r in self.by_kind.get("frame", []) if start <= r.start_ms < end)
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


def explicit_time(question):
    matches = re.findall(r"(?<!\d)(?:(\d{1,2})[:：])?(\d{1,3})\s*[:：]\s*([0-5]\d)(?:[.,](\d{1,3}))?(?!\d)", question)
    return [(int(h or 0) * 3600 + int(m) * 60 + int(s)) * 1000 + int(ms.ljust(3, "0"))
            for h, m, s, ms in matches[:3]]


def run(db_path, media_path, question, model, output_dir, provider, *, gate_model=None, pg_store=None, anchor_question=None, require_visual=False):
    """Run one independent question; write an audit trail and the original answer."""
    started = monotonic()
    if model != "doubao-seed-2.0-mini" or gate_model != "doubao-seed-2.1-lite":
        raise ValueError("剧情服务的证据判断与最终生成配置不匹配")
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True)
    index = Index(db_path, media_path, pg_store=pg_store)
    entries, row_refs, origins, trace, timings = {}, {}, defaultdict(list), [], Counter()
    timings["index_seconds"] = monotonic() - started
    searches, local_reads, reviews, queries_seen = 0, set(), 0, set()
    exhausted, new_clues = set(), set()
    review_attempted = False
    user_times = [t for t in dict.fromkeys(explicit_time(anchor_question if anchor_question is not None else question)) if 0 <= t < index.duration]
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
                    anchors.append((score["vector"] + score["keyword"], score["cosine"], score["weighted_terms"], row, ref))
            log("retrieval_hits", phase=phase, query=q, total=len(batch),
                embedding_seconds=round(embed_dt, 3), rank_seconds=round(score_dt, 3),
                vector=sum(s["vector"] for _, s in batch), keyword=sum(s["keyword"] for _, s in batch))
        temporal_start = monotonic()
        centers = list(user_times) if phase == "initial" else []
        for _, _, _, row, _ in sorted(anchors, key=lambda a: (-a[0], -(a[1] + 0.02 * min(12, a[2])), a[3].start_ms)):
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

    def pack(focus, limit):
        cited = {ref for claim in current_claims for ref in claim.get("refs", [])}
        words = terms(focus)
        ranked = sorted(entries.items(), key=lambda item: (
            item[0] in cited, item[1].kind == "observation",
            any(o.get("phase") == "local_focus" for o in origins[item[0]]),
            any(o.get("phase") == "local" for o in origins[item[0]]),
            "复听" in item[1].source,
            item[1].kind in DIRECT, len(words & item[1].words)), reverse=True)
        # Reserve space for coarse leads so a raw-text-heavy search can still drill into another scene.
        overviews = [(k, r) for k, r in ranked if r.kind in OVERVIEW]
        remaining = [(k, r) for k, r in ranked if r.kind not in OVERVIEW]
        remaining = overviews[:4] + remaining + overviews[4:]
        lines, seen_text, used = [], set(), 0
        for ref, r in remaining:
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
        row = entries[target["ref"]]
        mode = target.get("mode", "frames")
        if mode not in {"frames", "audio", "video"}:
            mode = "frames"
        center = index.center(row, target.get("hint", ""), target.get("at_ms"))
        left = min(max(0, center - 6000), max(0, index.duration - 12000))
        right = min(index.duration, left + 12000)
        if mode in {"frames","video"}:
            left=max(left,int(index.meta.get("video_start_ms",0)))
            right=min(right,int(index.meta.get("video_end_ms",index.duration)))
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
        rep, dt = model_call(gate_model, prompt, "source_review", True, **media)
        source = f"{mode}:{rep.get('request_id','')}"
        obs = Row(f"original-{left}-{right}-{mode}", "observation", left, right, rep["text"], str(target_dir), source, terms(rep["text"]))
        return obs, {"mode": mode, "left": left, "right": right, "anchor": target["ref"],
                     "media": [str(x) for x in media["images"]] if times else [str(next(iter(media.values())))],
                     "frame_times_ms": times,
                     "request_id": rep.get("request_id"), "model": rep.get("model", gate_model), "seconds": round(dt, 3)}

    save(output / "manifest.json", {"question": question, "model": model, "gate_model": gate_model,
         "database": str(index.path), "media": str(index.media), "source_sha256": index.sha, "duration_ms": index.duration,
         "retrieval_backend": "PostgreSQL + pgvector" if pg_store is not None else "SQLite",
         "threshold": THRESHOLD, "soft_supplemental_rounds": SOFT_SEARCH_ROUNDS, "max_supplemental_rounds": MAX_SEARCH_ROUNDS,
         "final_effort": "provider_default", "index_rows": len(index.rows)})
    search([question], "initial")
    stop = "no_new_evidence"

    def list_field(obj, field):
        value = obj.get(field)
        return value if isinstance(value, list) else []

    for decision_number in range(1, 9):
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
有充分依据才 answer，可以从不同时段的实际行为作有标明的推断。材料只有章节或半句但已知时段时优先 local 并指出原词或线索；仍缺另一场事件时选 search，以 1–2 个具体疑问补搜。已定位但人物、动作、听词或相邻画面仍难辨时选 review，按需要选 frames、video 或 audio。可用方式耗尽才 partial。
返回单个 JSON，action 只能取 {allowed}。格式：{{"action":"answer","claims":[{{"item":"该要点对原题的意义","status":"direct","refs":["E1"]}}],"gap":"未解决的具体疑点，或可作答理由","queries":[],"targets":[{{"ref":"E1","hint":"要核实的具体线索","at_ms":null,"mode":"frames"}}]}}。status 三选一：direct、inferred、missing。refs 与 targets 只使用材料里已有的 E 编号。at_ms 仅在证据支持精确时间时填原片毫秒，宽区间可留空。第二轮后只有取得关联新线索才可开启额外补搜。
同时提供 basis 字段。问题需要观察外观、相对位置或具体动作才可回答时填 visual，否则填 dialogue。
已有补搜 {searches} 轮，通常到两轮就检查是否有清晰的新线索。历史查询：{sorted(queries_seen)}。已做的局部查证：{sorted(local_reads)}。已回看片段数：{reviews}。上轮意见：{gap}
证据按原片绝对毫秒标注：
{pack(question + " " + gap, 14500)}"""
        rep, dt = model_call(gate_model, prompt, "gate", True)
        timings["gate_seconds"] += dt
        try:
            decision = json_object(rep["text"])
            if decision.get("action") not in allowed:
                raise ValueError("Action unavailable")
        except ValueError:
            retry, rt = model_call(gate_model, prompt + "\n上一次回复格式或动作无效。请只返回所列 JSON。", "gate_format_retry", True)
            timings["gate_seconds"] += rt
            try:
                decision = json_object(retry["text"])
                if decision.get("action") not in allowed:
                    raise ValueError("Illegal gate action")
            except ValueError:
                gap = "证据判断未能给出有效的后续动作，部分要点尚待确认。"
                stop = "partial"
                log("gate_format_exhausted", request_id=retry.get("request_id"))
                break
            log("gate_format_retry", original_request=rep.get("request_id"), request_id=retry.get("request_id"))
            rep = retry
        action = decision["action"]
        require_visual = require_visual or decision.get("basis") == "visual"
        current_claims = [{"item": str(c.get("item", "")), "status": str(c.get("status", "missing")),
                           "refs": [r for r in list_field(c,"refs") if isinstance(r, str) and r in entries]}
                          for c in list_field(decision,"claims") if isinstance(c, dict)]
        gap = str(decision.get("gap", ""))
        targets = [t for t in list_field(decision,"targets") if isinstance(t, dict) and isinstance(t.get("ref"),str)
                   and t["ref"] in entries][:MAX_REVIEW_WINDOWS]
        qs = [q.strip() for q in list_field(decision,"queries") if isinstance(q, str) and q.strip()][:2]
        # Do not finalize on chapter/scene paraphrases or on an uninspected frame alone.
        # Expand their actual source interval whenever the decision gives us a valid anchor.
        if require_visual and "review" in allowed and (action in {"answer","partial"} or decision_number==8):
            anchors = [r for c in current_claims for r in c["refs"] if r in entries]
            if not anchors:
                anchors = [ref for ref,row in entries.items() if row.kind in {"clip","scene","frame"}]
            if anchors:
                ref = anchors[0]
                if user_times:
                    ref = min(entries, key=lambda r: abs(entries[r].mid-user_times[0]))
                action = "review"
                targets = [{"ref":ref, "hint":anchor_question or question, "mode":"frames",
                            "at_ms":user_times[0] if user_times else None}]
        if require_visual and action=="review" and targets and all(t.get("mode")=="audio" for t in targets):
            targets[0] = {**targets[0],"mode":"frames"}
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
        if action in {"answer", "partial"}:
            stop = action
            break
        if action == "search":
            if searches >= SOFT_SEARCH_ROUNDS:
                cited = {ref for c in current_claims for ref in c["refs"]} | {t["ref"] for t in targets}
                qs = [q for q in qs if cited & new_clues or any(terms(q) & entries[r].words for r in new_clues)]
            if not qs or all(normalized(q) in queries_seen for q in qs):
                exhausted.add("search")
                gap += "（当前线索没有产生新查询，请选择其他查证方式或说明剩余缺口。）"
                continue
            searches += 1
            added = search(qs, f"supplement_{searches}")
            if added:
                exhausted.clear()
            else:
                gap += "（此次查询没有新增条目，请检查已有证据或改用可定位的核验。）"
        elif action == "local":
            expanded = [local_target(t["ref"], str(t.get("hint", "")) or gap, t.get("at_ms")) for t in targets]
            if any(expanded):
                exhausted.clear()
            else:
                exhausted.add("local")
                gap += "（局部范围未增加可用话轮，请换证据来源或说明缺口。）"
            dump()
        elif action == "review":
            if not targets:
                exhausted.add("review")
                gap += "（本次没有可定位的原片时段，可先补搜。）"
                continue
            specs = {}
            for target in targets:
                center = index.center(entries[target["ref"]], target.get("hint", ""), target.get("at_ms"))
                left = min(max(0, center - 6000), max(0, index.duration - 12000))
                key = (left, target.get("mode") if target.get("mode") in {"frames", "audio", "video"} else "frames")
                if key in specs:
                    specs[key]["hint"] += "；" + str(target.get("hint", ""))
                else:
                    specs[key] = {**target, "hint": str(target.get("hint", "")), "mode": key[1], "at_ms": center}
            targets = list(specs.values())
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
    else:
        stop = "decision_limit"

    visual_refs = [ref for ref,row in entries.items() if row.kind=="observation" and
                   row.source.startswith(("frames:", "video:"))]
    if require_visual and not visual_refs:
        stop = "partial"
        gap += "（当前尚无原始画面核验记录，视觉细节只能作为未确认线索。）"
    claims = json.dumps(current_claims, ensure_ascii=False)
    prompt = f"""{VIEWER_STYLE}
回答刚看过该影片的观众：{question}
只用有原话、带对白的短片或原片核验记录支持的事实和推断。完整话轮优先于场景摘要。返回单个包含 answer_parts 的 JSON 对象。
已核验的原画记录：{visual_refs}。回答视觉细节时优先引用这些记录。
逐项依据：{claims}。核验结论或缺口：{gap}。停止状态：{stop}
原片绝对毫秒的证据：
{pack(question + " " + gap, 24000)}"""
    final, dt = model_call(model, prompt, "final", False)
    save(output/"final-response.json", final)
    try:
        response = json_object(final["text"])
        answer, refs, links = read_answer(response)
        if not isinstance(answer,str) or not answer.strip() or not isinstance(refs,list):
            raise ValueError("缺少正文")
    except (KeyError, ValueError):
        refs, links = [], []
        answer = "这段情节我还没法说准。"
    valid_refs = [ref for ref in refs if isinstance(ref,str) and ref in entries and
                  (entries[ref].kind in DIRECT or (entries[ref].kind=="clip" and entries[ref].body))]
    if stop == "answer" and not valid_refs:
        answer = "这段情节我还没找到能确认的原话或画面，暂时说不准。"
    if require_visual and not visual_refs:
        answer = "这段画面我没能看清，暂时没法确定。"
        valid_refs = []
    timings["final_seconds"] = dt
    log("final", model=final.get("model", model), request_id=final.get("request_id"), seconds=round(dt, 3),
        usage=final.get("usage", {}), stop=stop)
    result = {"question": question, "answer": answer, "links": links, "model": final.get("model", model),
              "request_id": final.get("request_id"), "source_sha256": index.sha, "gate_model": gate_model,
              "retrieval_backend": "PostgreSQL + pgvector" if pg_store is not None else "SQLite",
              "final_input_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
              "final_effort": "provider_default", "stop_reason": stop, "supplemental_rounds": searches,
              "local_actions": len(local_reads), "verified_windows": reviews, "candidates": len(entries),
              "citation_ranges": [{"ref":ref,"start_ms":entries[ref].start_ms,"end_ms":entries[ref].end_ms,
                                   "title":next((c["item"] for c in current_claims if ref in c["refs"]), "查看原片证据")}
                                  for ref in dict.fromkeys(valid_refs)
                                  if ref in entries and (entries[ref].kind in DIRECT or
                                                         (entries[ref].kind=="clip" and entries[ref].body))],
              "elapsed_seconds": round(monotonic() - started, 3), "timings": {k: round(v, 3) for k,v in timings.items()}}
    if not result["citation_ranges"] and visual_refs:
        result["citation_ranges"] = [dict(ref=r,start_ms=entries[r].start_ms,end_ms=entries[r].end_ms,
                                         title="本题已核验的原画") for r in visual_refs]
    save(output / "result.json", result)
    return result
