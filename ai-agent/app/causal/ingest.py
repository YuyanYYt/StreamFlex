"""Build the audio, frame, short-video and scene indices for an uploaded original."""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter, defaultdict
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from dataclasses import replace
from itertools import islice
import json
import re

from .cloud import digest, file_digest, json_object, write_json
from .corpus import Document
from .media import intervals

CLIP_BUILD_VARIANT = "clip-visual-384-4fps-v2"


def batches(items, size):
    it = iter(items)
    while group := list(islice(it, size)):
        yield group


def _combine_words(words):
    return re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])| (?=[.,!?;:，。！？；：])",
                  "", " ".join(words)).strip()


def parse_transcript(film, duration, transcription):
    segments = []
    for item in transcription.get("transcripts", []):
        for raw in item.get("sentences", []):
            text = str(raw.get("text", "")).strip()
            if not text:
                continue
            start = max(0, int(raw["begin_time"]))
            end = min(duration, int(raw["end_time"]))
            if end <= start:
                continue
            words = []
            for word in raw.get("words") or []:
                at = max(0, min(duration, int(word["begin_time"])))
                stop = max(at, min(duration, int(word["end_time"])))
                text_word = str(word.get("text") or word.get("word") or "").strip()
                if text_word:
                    words.append([at, stop, text_word + str(word.get("punctuation") or "")])
            metadata = {"words": words, "speaker": raw.get("speaker_id")}
            segments.append(Document(film, start, end, "asr", text, details=metadata,
                                     key=str(raw.get("sentence_id", len(segments)))))
    return sorted(segments, key=lambda row: (row.start_ms, row.end_ms))


class Transcript:
    def __init__(self, rows):
        self.rows = rows
        self.words = sorted(
            (start, end, text) for row in rows for start, end, text in
            ((row.details or {}).get("words") or [(row.start_ms, row.end_ms, row.text)])
        )
        self.starts = [word[0] for word in self.words]

    def window(self, start, end):
        left = bisect_left(self.starts, max(0, start - 10000))
        right = bisect_left(self.starts, end)
        return _combine_words(
            text for a, b, text in self.words[left:right] if start <= (a + b) / 2 < end
        )[:500]

    def around(self, start, end):
        return [
            {"start_ms": row.start_ms, "end_ms": row.end_ms, "line": row.text}
            for row in self.rows if row.start_ms < end and row.end_ms > start
        ][:55]


def transcribe_in_parts(corpus, film: str, duration: int) -> dict:
    core_length = 150000
    pad = 3500
    parts = [
        (lo, min(lo + core_length, duration), max(lo - pad, 0), min(lo + core_length + pad, duration))
        for lo in range(0, duration, core_length)
    ]

    def recognize(interval):
        lo, hi, start, end = interval
        raw = corpus.cloud.transcribe(corpus.media.asr_audio(film, start, end))
        output = []
        for channel in raw.get("transcripts", []):
            for row in channel.get("sentences") or []:
                row = dict(row)
                row["begin_time"] = min(end, start + int(row["begin_time"]))
                row["end_time"] = min(end, start + int(row["end_time"]))
                if not lo <= (row["begin_time"] + row["end_time"]) / 2 < hi:
                    continue
                row["words"] = [
                    {**word, "begin_time": min(end, start + int(word["begin_time"])),
                     "end_time": min(end, start + int(word["end_time"]))}
                    for word in row.get("words") or []
                ]
                output.append(row)
        print(f"{film} cloud ASR {lo}–{hi} ms, {len(output)} sentences", flush=True)
        return output

    with ThreadPoolExecutor(max_workers=6) as pool:
        sentences = [row for rows in pool.map(recognize, parts) for row in rows]
    sentences.sort(key=lambda row: (row["begin_time"], row["end_time"]))
    kept = []
    for row in sentences:
        if kept and row["text"].strip() == kept[-1]["text"].strip() and row["begin_time"] < kept[-1]["end_time"]:
            continue
        row["sentence_id"] = len(kept)
        kept.append(row)
    return {"transcripts": [{"sentences": kept}], "model": corpus.cloud.asr_model,
            "method": "150 s original audio + 3.5 s left/right overlap", "parts": parts}


def transcribe(corpus, film):
    cloud, root = corpus.cloud, corpus.root
    corpus.stage(film, "asr", "running")
    source = corpus.sources[film]
    if not source.has_audio:
        corpus.stage(film, "asr", "completed", "Original has no audio")
        return Transcript([])
    path = root / "asr" / f"{film}.json"
    if path.is_file():
        raw = json.loads(path.read_text(encoding="utf-8"))
    else:
        original = corpus.media.whole_audio(film)
        key = digest([cloud.asr_model, file_digest(original), "word-times"])
        cache = root / "transcriptions"
        existing = (cache / f"{key}.json").exists() or (cache / f"{key}.task.json").exists()
        if existing or original.stat().st_size <= 6_000_000:
            raw = cloud.transcribe(original)
        else:
            raw = transcribe_in_parts(corpus, film, source.duration_ms)
        write_json(path, raw)
    rows = parse_transcript(film, source.duration_ms, raw)
    existing = corpus.existing(film, "asr")
    for group in batches((row for row in rows if row.id not in existing), 20):
        vectors = cloud.embed([("text", row.text) for row in group])
        corpus.store(list(zip(group, vectors)))
    corpus.stage(film, "asr", "completed", f"{len(rows)} sentences")
    print(f"{film} asr {len(rows)} rows", flush=True)
    return Transcript(rows)


def process(corpus, label, plans, func, workers, progress):
    """Bound submitted work and flush finished vectors in reusable transactions."""
    plans = list(plans)
    total = len(plans)
    progress(label, 0, total)
    plans = iter(plans)
    pending = {}
    errors = []
    ready = []
    completed = 0
    processed = 0
    next_progress = 200
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix=label) as pool:
        def fill():
            while len(pending) < workers * 2:
                item = next(plans, None)
                if item is None:
                    break
                pending[pool.submit(func, item)] = item

        fill()
        while pending:
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            processed += len(done)
            for future in done:
                item = pending.pop(future)
                try:
                    entries = future.result()
                except Exception as exc:
                    errors.append((str(item)[:350], str(exc)[:450]))
                    if len(errors) <= 5:
                        print(f"{label} error {errors[-1]}", flush=True)
                    continue
                ready.extend(entries)
                completed += len(entries)
            if len(ready) >= 24 or not pending:
                corpus.store(ready)
                ready = []
                progress(label, processed, total)
            if completed >= next_progress:
                print(f"{label} {completed} rows, {len(errors)} errors", flush=True)
                next_progress = (completed // 200 + 1) * 200
            fill()
    return completed, errors


def frame_index(corpus, films, workers, progress):
    plans = []
    counts = Counter()
    for film in films:
        corpus.stage(film, "frame", "running")
        duration = corpus.duration_ms(film)
        existing = corpus.existing(film, "frame")
        for at in range(0, duration, 2000):
            row = Document(film, at, min(duration, at + 1), "frame", "")
            counts[film] += 1
            if row.id not in existing:
                plans.append(row)

    def encode(group):
        rows = [replace(doc, asset=corpus.frame(doc.film, doc.start_ms)) for doc in group]
        vectors = corpus.cloud.embed([("image", row.asset) for row in rows])
        return list(zip(rows, vectors))

    completed, errors = process(corpus, "frame", batches(plans, 10), encode, workers, progress)
    return check_stage(corpus, "frame", "frame", counts, completed, errors)


def check_stage(corpus, stage, kind, totals, completed, errors, *, build_variant=None):
    failures = []
    for film, expected in totals.items():
        actual = len(corpus.existing(film, kind, build_variant=build_variant))
        good = actual == expected
        corpus.stage(film, stage, "completed" if good else "incomplete", f"{actual}/{expected}")
        print(f"{film} {stage} {actual}/{expected}", flush=True)
        if not good:
            failures.append(film)
    if errors or failures:
        write_json(corpus.root / "index-errors" / next(iter(totals)) / f"{stage}.json", errors)
        if failures:
            raise RuntimeError(f"{stage}: {len(errors)} request failures and {len(failures)} incomplete films")
    return completed


def short_clip_index(corpus, transcripts, workers, progress):
    kind = "clip"
    plans = []
    counts = Counter()
    for film, transcript in transcripts.items():
        corpus.stage(film, kind, "running")
        existing = corpus.existing(film, kind, build_variant=CLIP_BUILD_VARIANT)
        slices = intervals(corpus.duration_ms(film), 2000, 1000)
        for start, end in slices:
            text = transcript.window(start, end)
            doc = Document(film, start, end, kind, text, details={
                "embedding": "video+transcript" if text else "video", "build_variant": CLIP_BUILD_VARIANT,
            })
            counts[film] += 1
            if doc.id not in existing:
                plans.append(doc)

    def encode(doc):
        path = corpus.media.cut(doc.film, doc.start_ms, doc.end_ms, index=True, audio=False).video
        visual = corpus.media.embedding_video(doc.film, doc.start_ms, doc.end_ms)
        inputs = [("video", visual)]
        if doc.text:
            inputs.append(("text", doc.text))
        vector = corpus.cloud.embed(inputs, fusion=bool(doc.text), fps=1)[0]
        return [(replace(doc, asset=path, details={**doc.details, "visual_transport": str(
            visual.relative_to(corpus.root))}), vector)]

    completed, errors = process(corpus, kind, plans, encode, workers, progress)
    check_stage(corpus, kind, kind, counts, completed, errors, build_variant=CLIP_BUILD_VARIANT)


def _entities(item):
    result = []
    for entity in item.get("entities") or []:
        if not isinstance(entity, dict):
            continue
        label = str(entity.get("name") or "").strip()
        kind = str(entity.get("kind") or "").strip()
        if label and kind in {"person", "object", "location", "organization"}:
            result.append({"name": label[:120], "kind": kind,
                           "role": str(entity.get("role") or "")[:100]})
    return result[:20]


def _scene_payload(text):
    try:
        result = json.loads(text.strip())
    except json.JSONDecodeError:
        result = json_object(text)
    if isinstance(result, list):
        result = {"events": result}
    if not isinstance(result, dict):
        raise ValueError("Scene output did not contain structured source observations")
    events = result.get("events")
    items = [row for row in events if isinstance(row, dict)] if isinstance(events, list) else []
    description = result.get("summary")
    description = description.strip() if isinstance(description, str) else ""
    if not description:
        description = " ".join(item["what"].strip() for item in items
                               if isinstance(item.get("what"), str) and item["what"].strip())
    if not description:
        raise ValueError("Scene description returned no observation")
    return description, items


def _describe_scene(corpus, transcript, film, start, end):
    clip = corpus.clip(film, start, end)
    visual = corpus.media.embedding_video(film, start, end)
    timecoded = json.dumps(transcript.around(start, end), ensure_ascii=False)
    prompt = (
        f"这是同一影片的连续画面，绝对区间 [{start}, {end}] 毫秒。"
        "用于通用检索建库。写出画面实际发生的动作、人物交互、物件流向、字样，"
        "结合下方原声转写标明说话内容，能听辨的角色身份由证据确定。"
        "身份不可确认时注明。按可观察动作、对白转折拆事件，每件事单列。"
        "事件起止毫秒是原片绝对时码。link 仅记录转写直接说明的事件关系。"
        "用原声语言保留人名、物品原称及关键话语，主要说明用中文。"
        '输出 JSON {"summary":"详细场景说明","events":[{"start_ms":1,"end_ms":2,'
        '"what":"动作或对白","link":"","entities":[{"name":"原称或已确认名字",'
        '"kind":"person|object|location|organization","role":"该事件的角色"}]}]}。'
        f"\n带绝对时间的生转写：{timecoded}"
    )
    reply = corpus.cloud.chat(prompt, video=(visual,), video_fps=2, effort="none",
                              json_output=True, max_tokens=2400)
    try:
        description, items = _scene_payload(reply.text)
    except ValueError:
        reply = corpus.cloud.chat(
            prompt, video=(visual,), video_fps=2, effort="none", json_output=True, max_tokens=2400,
            system=(
                "你是在原片画面上做证据观察。先写出实际可见的人物、动作、物件或文字，"
                "再用转写补充。输出一个包含字符串 summary 与数组 events 的 JSON 对象。"
                "每项事件用 what 描述观察。逐字转写只用于核实原片对白。"
            ),
        )
        description, items = _scene_payload(reply.text)
    scene = Document(film, start, end, "scene", description, clip.video,
                     {"model": reply.model, "request_id": reply.request_id, "video_fps": 2})
    rows = [scene]
    for index, item in enumerate(items[:16]):
        what = str(item.get("what") or "").strip()
        if not what:
            continue
        try:
            low, high = int(item["start_ms"]), int(item["end_ms"])
            if not start <= low < high <= end:
                low, high = start, end
        except (ValueError, OverflowError, TypeError, KeyError):
            low, high = start, end
        entities = _entities(item)
        custom_terms = " ".join(entity["name"] for entity in entities)
        rows.append(Document(
            film, low, high, "event", what + ("\n" + custom_terms if custom_terms else ""),
            details={"scene": scene.id, "entities": entities, "link": str(item.get("link") or "")[:500],
                     "model": reply.model, "request_id": reply.request_id, "approximate_time": True},
            key=f"{start}-{index}",
        ))
    return rows


def scene_index(corpus, transcripts, workers, progress):
    counts = Counter()
    plans = []
    for film in transcripts:
        corpus.stage(film, "scene", "running")
        existing = corpus.existing(film, "scene")
        for start, end in intervals(corpus.duration_ms(film), 27000, 24000):
            counts[film] += 1
            if Document(film, start, end, "scene", "").id not in existing:
                plans.append((film, start, end))
    graph_rows = defaultdict(list)

    def encode(item):
        film, start, end = item
        rows = _describe_scene(corpus, transcripts[film], film, start, end)
        vectors = corpus.cloud.embed([("text", doc.text) for doc in rows])
        return list(zip(rows, vectors))

    completed, errors = process(corpus, "scene", plans, encode, workers, progress)
    check_stage(corpus, "scene", "scene", counts, completed, errors)
    with corpus.evidence.connection() as conn:
        for row in conn.execute("""
            SELECT film,start_ms,end_ms,kind,body,details,id FROM evidence
            WHERE kind='event' AND film=ANY(%s) ORDER BY film,start_ms,end_ms,id
        """, (list(transcripts),)):
            graph_rows[row["film"]].append(row)
    for film in transcripts:
        with corpus.evidence.connection() as conn:
            _store_event_graph(conn, graph_rows[film])
        corpus.stage(film, "graph", "completed", f"{len(graph_rows[film])} extracted events")


def _store_event_graph(conn, rows):
    last = None
    for row in rows:
        film, ident, data = row["film"], row["id"], row["details"]
        if data.get("scene"):
            conn.execute("""
                INSERT INTO evidence_relation (film,left_id,right_id,kind) VALUES (%s,%s,%s,'within_scene')
                ON CONFLICT DO NOTHING
            """, (film, data["scene"], ident))
        if last:
            conn.execute("""
                INSERT INTO evidence_relation VALUES (%s,%s,%s,'next_event',%s) ON CONFLICT DO NOTHING
            """, (film, last, ident, data.get("link") or ""))
        last = ident
        for entity in data.get("entities", []):
            key = re.sub(r"[\W_]+", "", entity["name"].casefold())
            if key:
                conn.execute("INSERT INTO evidence_entity VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                             (film, key, entity["name"], entity["kind"]))
                conn.execute("INSERT INTO evidence_mention VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                             (film, ident, key, entity["role"]))


def chapter_index(corpus, films, workers, progress):
    counts = Counter()
    plans = []
    for film in films:
        corpus.stage(film, "chapter", "running")
        existing = corpus.existing(film, "chapter")
        for start in range(0, corpus.duration_ms(film), 120000):
            end = min(corpus.duration_ms(film), start + 120000)
            doc = Document(film, start, end, "chapter", "")
            counts[film] += 1
            if doc.id not in existing:
                plans.append(doc)

    def encode(doc):
        scenes = corpus.range(doc.film, doc.start_ms, doc.end_ms, kinds=("scene",), limit=18)
        prompt = (
            "这是一段长视频的若干具体场景记录。归纳成便于后续查找的章节描述。"
            "保留按时间排序的主要动作、人物、物品、对白和用语。用中文输出简约的连续短文。\n" +
            "\n".join(f"[{row.start_ms}–{row.end_ms}] {row.text}" for row in scenes)
        )
        reply = corpus.cloud.chat(prompt, effort="none", max_tokens=600)
        doc = replace(doc, text=reply.text, details={"model": reply.model, "request_id": reply.request_id})
        vector = corpus.cloud.embed([("text", reply.text)])[0]
        return [(doc, vector)]

    completed, errors = process(corpus, "chapter", plans, encode, workers, progress)
    return check_stage(corpus, "chapter", "chapter", counts, completed, errors)


def build(corpus, film, workers, progress):
    stages = {
        "frame": ("STORY_FRAME", "画面帧向量化", 12, 26),
        "clip": ("STORY_CLIP", "带时码的短片向量化", 26, 70),
        "scene": ("STORY_SCENE", "提取并索引场景与事件", 70, 92),
        "chapter": ("STORY_CHAPTER", "整理章节目录", 92, 99),
    }

    def report(label, processed, total):
        stage, message, start, end = stages[label]
        if total:
            progress(stage, start + round((end - start) * processed / total), f"{message}（{processed}/{total}）")
        else:
            progress(stage, end, message)

    progress("STORY_ASR", 5, "云端转写原声并保存时码")
    transcript = transcribe(corpus, film)
    frame_index(corpus, [film], workers, report)
    short_clip_index(corpus, {film: transcript}, workers, report)
    scene_index(corpus, {film: transcript}, workers, report)
    chapter_index(corpus, [film], workers, report)
