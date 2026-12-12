"""Build and seal content-addressed evidence for an arbitrary original film."""
from bisect import bisect_left
import asyncio
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
from itertools import chain, islice, takewhile, zip_longest
from threading import Event
from typing import TypedDict

from langgraph.graph import END, START, StateGraph
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
import tempfile
import sys
import time
from uuid import uuid4

import numpy as np

from ..causal.media import Media, intervals
from ..jobs import check_cancelled
from .alignment import adjacent_pair, differences
from .captions import group_samples, normalize
from .provider import DIMENSIONS, EMBED_MODEL, data_url
from .relation_ingest import EntityLayer, assemble_relations, event_observation, prepare_entity_layer
from .route import json_object, save
from .schema import ALL_EVIDENCE, FRAME_ONLY, SCHEMA

LITE = "doubao-seed-2.1-lite"
EVENT_MODEL = "doubao-seed-evolving"
FINAL_MODEL = "doubao-seed-2.0-mini"
PACK = struct.Struct(f"<{DIMENSIONS}f")


def parallel_results(pool, function, items, limit, *, cancelled=None):
    """Run only a bounded number of pending tasks and refill as workers finish."""
    def invoke(item):
        # Queued workers can start after the producer's last cancellation check.
        check_cancelled(cancelled)
        return function(item)

    items = iter(items)
    check_cancelled(cancelled)
    pending = {pool.submit(invoke, item) for item in islice(items, limit)}
    try:
        while pending:
            done, _ = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
            check_cancelled(cancelled)
            # Read the completed batch before launching more work, so a failure stops new requests.
            results = [future.result() for future in done]
            pending.difference_update(done)
            pending.update(pool.submit(invoke, item) for item in islice(items, len(done)))
            yield from results
    finally:
        for future in pending:
            future.cancel()


def run_process(command, *, timeout, cancelled):
    """Reap subprocesses before reporting a cancelled index as terminal."""
    check_cancelled(cancelled)
    with subprocess.Popen(command) as process:
        deadline = time.monotonic() + timeout
        try:
            while process.poll() is None:
                check_cancelled(cancelled)
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise subprocess.TimeoutExpired(command, timeout)
                try:
                    process.wait(timeout=min(remaining, 0.5))
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        if process.returncode:
            raise subprocess.CalledProcessError(process.returncode, command)


def subtitles(folder, media, source, cancelled=None):
    check_cancelled(cancelled)
    cached = folder / "subtitles.json"
    if cached.exists():
        return json.loads(cached.read_text())
    work = folder / "subtitle-frames"
    work.mkdir(exist_ok=True)
    run_process([media.ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(source.path),
                    "-map", "0:v:0", "-vf", "fps=5:start_time=0,scale='min(1280,iw)':-2",
                    "-q:v", "3", "-start_number", "0", str(work / "%09d.jpg")],
                cancelled=cancelled, timeout=max(600, source.duration_ms / 500))
    images = sorted(work.glob("*.jpg"))
    if not images:
        images = [media.frame(source.film, 0)]
    listing = folder / "ocr-input.txt"
    listing.write_text("\n".join(map(str, images))+"\n")
    swift = Path(__file__).with_name("read_frames.swift")
    binary = folder.parent / ("vision-" + hashlib.sha256(swift.read_bytes()).hexdigest()[:16])
    if not binary.exists():
        staged = binary.with_suffix("." + uuid4().hex)
        try:
            run_process(["swiftc", "-parse-as-library", "-O", str(swift), "-o", str(staged)],
                        cancelled=cancelled, timeout=300)
            staged.replace(binary)
        finally:
            staged.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(dir=folder, prefix="ocr-") as workdir:
        output = Path(workdir) / "results.jsonl"
        run_process([str(binary), str(listing), str(output)], cancelled=cancelled, timeout=max(600, source.duration_ms / 250))
        samples = []
        with output.open() as stream:
            for line in stream:
                sample = json.loads(line)
                if sample.get("error"):
                    raise RuntimeError("字幕识别失败：" + sample["error"])
                parts = [r for r in sample["lines"] if r["confidence"] >= 0.35 and normalize(r["text"])]
                if not parts or sample["ms"] >= source.duration_ms:
                    continue
                parts.sort(key=lambda r: (-round(r["y"], 2), r["x"]))
                text = " ".join(r["text"].strip() for r in parts)
                samples.append(dict(ms=sample["ms"], path=sample["path"], text=text, key=normalize(text),
                                    confidence=min(r["confidence"] for r in parts)))
    rows = group_samples(samples, source.duration_ms, source.sha256)
    save(cached, rows)
    return rows


async def transcribe_with_cancellation(folder, cancelled):
    from . import seed_asr

    task = asyncio.create_task(seed_asr.transcribe(folder))
    try:
        while not task.done():
            check_cancelled(cancelled)
            await asyncio.wait({task}, timeout=0.5)
        return task.result()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


def speech(folder, media, source, root, cancelled=None):
    check_cancelled(cancelled)
    if not source.has_audio:
        return []
    engine = os.environ.get("STORY_ASR_ENGINE","seed").strip().lower()
    if engine not in {"seed","whisper"}:
        raise ValueError("STORY_ASR_ENGINE 仅支持 seed 或 whisper")
    target = folder / ("seed-asr.json" if engine=="seed" else "asr.json")
    if not target.is_file():
        media._process(folder / "audio-16khz.wav", ["-i", str(source.path), "-map", "0:a:0", "-vn",
                       "-af", "aresample=16000:async=1:first_pts=0", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le"])
        if engine=="seed":
            from . import seed_asr
            rows = asyncio.run(transcribe_with_cancellation(folder, cancelled))
            check_cancelled(cancelled)
            save(target,{"model":seed_asr.MODEL,"segments":rows})
            return rows
        checkpoint = os.environ.get("STORY_WHISPER_MODEL") or str(root / "models/whisper-turbo-4bit")
        if not Path(checkpoint).is_dir() and not os.environ.get("STORY_WHISPER_MODEL"):
            checkpoint = "mlx-community/whisper-large-v3-turbo-4bit"
        run_process([os.getenv("STORY_WHISPER_PYTHON") or sys.executable,
                     str(Path(__file__).with_name("whisper_worker.py")), str(folder), checkpoint],
                    cancelled=cancelled, timeout=max(900, source.duration_ms / 250))
    return json.loads(target.read_text())["segments"]


def save_row(db, ident, kind, start, end, body, path, source, ref):
    db.execute("""INSERT OR IGNORE INTO evidence
                (id,kind,start_ms,end_ms,body,asset_path,source,source_ref) VALUES(?,?,?,?,?,?,?,?)""",
               (ident, kind, start, end, body, str(path or ""), source, ref))


def link(db, parent, children):
    db.executemany("INSERT OR IGNORE INTO constituents VALUES (?,?)", ((parent, child) for child in children))


def generated(db, ident, kind, start, end, provider, model, prompt, path, children):
    existing = db.execute("SELECT body FROM evidence WHERE id=?", (ident,)).fetchone()
    if existing:
        return existing[0]
    reply = provider.chat(model, prompt, stage="index_"+kind, low=True, video=path)
    body = reply["text"].strip()
    if kind == "event":
        body, mentions = event_observation(body)
    with db:
        save_row(db, ident, kind, start, end, body, path if kind=="scene" else "", reply["model"], ident)
        db.execute("INSERT INTO text_summaries VALUES(?,?,?,?)", (ident,reply["model"],reply["request_id"],body))
        if kind == "event":
            observed = [(entity_kind, name, role) for (entity_kind, name), role in mentions.items()]
            db.execute("INSERT INTO event_observations VALUES(?,?)", (ident, json.dumps(observed, ensure_ascii=False)))
        link(db, ident, children)
    return body


def dialogue_rows(db, source, media, provider, captions, segments, pool, workers, *, cancelled=None):
    duration = source.duration_ms
    word_spans = []
    with db:
        for row in captions:
            save_row(db,row["evidence_id"],"subtitle",row["start_ms"],row["end_ms"],row["text"],
                     row["asset_path"],"屏幕字幕 OCR",f'{row["frame_ms"]}ms')
        for number, seg in enumerate(segments):
            ident = f"asr:{number:06d}"
            start, end = max(0,round(seg["start"]*1000)),min(duration,round(seg["end"]*1000))
            if start>=end:
                continue
            save_row(db,ident,"asr",start,end,seg["text"],"","原声转写",ident)
            for word in seg.get("words") or [seg]:
                word_spans.append((round(word["start"]*1000),round(word["end"]*1000),word["text"]))
    starts = [r["start_ms"] for r in captions]
    reviews = []
    for number, seg in enumerate(segments):
        a, b = round(seg["start"]*1000), round(seg["end"]*1000)
        near = captions[max(0,bisect_left(starts,a-550)-1):bisect_left(starts,b+551)]
        pair,_ = adjacent_pair(seg,near)
        if not pair or not differences(pair["normalized_audio"],pair["normalized_ocr"]):
            continue
        rows = pair["selection"]
        if not all(r["agreeing_frames"]>=2 and r["agreeing_frames"]/r["observed_frames"]>=0.55 for r in rows):
            continue
        refs=[f"asr:{number:06d}",*(r["evidence_id"] for r in rows)]
        start,end=pair["window_start"],pair["window_end"]
        if reviews and start-reviews[-1][1]<=650 and end-reviews[-1][0]<=10500:
            reviews[-1][1]=max(reviews[-1][1],end)
            reviews[-1][2].extend(refs)
        else:
            reviews.append([start,end,refs])
    pending_reviews = []
    scheduled = set()
    for start, end, refs in reviews:
        start, end = max(0, start - 400), min(duration, end + 400)
        ident = f"listen:{start}:{end}"
        if ident in scheduled or db.execute("SELECT 1 FROM evidence WHERE id=?", (ident,)).fetchone():
            continue
        scheduled.add(ident)
        pending_reviews.append((ident, start, end, refs))

    def listen(target):
        check_cancelled(cancelled)
        ident, start, end, refs = target
        path = media.asr_audio(source.film, start, end)
        check_cancelled(cancelled)
        reply = provider.chat(
            LITE,
            "只复听这段原声，逐字记录。返回 JSON，含 transcript、clarity（clear/partial/inaudible）、uncertainty。听不清的字保留未知。",
            stage="offline_conflict_audio", audio=path, low=True,
        )
        data = json_object(reply["text"])
        if data.get("clarity") not in {"clear","partial","inaudible"} or not isinstance(data.get("transcript"), str):
            raise ValueError("原声复听未返回有效记录")
        return ident, start, end, refs, path, reply, data

    for ident, start, end, refs, path, reply, data in parallel_results(pool, listen, pending_reviews, workers, cancelled=cancelled):
        body = data["transcript"] or "听不清"
        if data.get("uncertainty"):
            body += "（复听不确定处：" + str(data["uncertainty"]) + "）"
        with db:
            save_row(db, ident, "asr", start, end, body, path, "离线疑难原声复听", reply["request_id"])
            db.execute("INSERT INTO audio_review_details VALUES(?,?,?,?,?,?)",
                       (ident, data["clarity"], str(data.get("uncertainty","")),
                        reply["model"], reply["request_id"], json.dumps(data, ensure_ascii=False)))
            link(db, ident, refs)
    return sorted(word_spans)


def overlap(db, kinds, start, end):
    marks=",".join("?" for _ in kinds)
    return list(db.execute(f"SELECT id,body FROM evidence WHERE kind IN ({marks}) AND start_ms<? AND end_ms>? ORDER BY start_ms,id",(*kinds,end,start)))


def prepare_assets(source, media, workers, *, cancelled=None):
    film, duration = source.film, source.duration_ms
    frames = (("frame", start, min(duration, start + 1))
              for start in range(source.video_start_ms, source.picture_end, 2000))
    clips = (("clip", start, end) for start, end in source.picture_windows(2000, 1000))

    def make_asset(spec):
        check_cancelled(cancelled)
        kind, start, end = spec
        path = media.frame(film, start) if kind == "frame" else media.embedding_video(film, start, end)
        return kind, start, end, path

    if workers == 1:
        return list(map(make_asset, chain(frames, clips)))
    tasks = (item for pair in zip_longest(frames, clips) for item in pair if item is not None)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(parallel_results(pool, make_asset, tasks, workers, cancelled=cancelled))


def register_assets(db, words, assets):
    word_starts = [word[0] for word in words]
    with db:
        for kind, start, end, path in assets:
            ident = f"{kind}:{start}"
            if kind == "frame":
                save_row(db, ident, kind, start, end, "", path, "原画帧", f"{start}ms")
                continue
            left = max(0, bisect_left(word_starts, start) - 1)
            right = bisect_left(word_starts, end)
            dialogue = "".join(word[2] for word in words[left:right] if word[1] > start)
            save_row(db, ident, kind, start, end, dialogue, path, "原片短片及同期词级转写", ident)
            link(db, ident, [row[0] for row in overlap(db, ("subtitle", "asr"), start, end)])

def generate_windows(database, source, media, provider, progress, pool, workers, stop, *, cancelled=None):
    film = source.film

    def describe_window(window):
        check_cancelled(cancelled)
        # A SQLite connection belongs to one thread. generated() holds a transaction only for its writes.
        start, end = window
        with closing(sqlite3.connect(database, timeout=30)) as connection:
            rows = overlap(connection, ("subtitle", "asr"), start, end)
            refs = [row[0] for row in rows] + [row[0] for row in overlap(connection, ("frame",), start, end)]
            path = media.cut(film, start, end, index=True).video
            check_cancelled(cancelled)
            text = "\n".join(row[1] for row in rows)
            dialogue = "\n".join(f"{'原声' if ident.startswith(('asr:', 'listen:')) else '字幕'}：{body}" for ident, body in rows)
            scene = generated(connection, f"scene:{start}", "scene", start, end, provider, LITE,
                              "按先后概述原画中可见的人物与行动，标出不确定的说话人。同期文字：\n" + text, path, refs)
            check_cancelled(cancelled)
            generated(connection, f"event:{start}", "event", start, end, provider, EVENT_MODEL,
                      "提取本段可核实的事件、行动人和对象，保留关键原词及详细经过。"
                      "在 entities 中单列有依据的人物及关键物品，保留该段实际使用的称呼和作用。"
                      "证据不足以辨认的身份和泛称略过，标题和检索词不作实体。"
                      '输出 JSON {"description":"详细事件正文","entities":[{"kind":"person 或 object",'
                      '"name":"原称","role":"此事件中的可核实作用"}]}。\n同期场景记录：\n' + scene
                      + "\n同期字幕和原声转写：\n" + dialogue,
                      path, [f"scene:{start}", *refs])

    plans = source.picture_windows(27000, 24000)
    progress("STORY_SCENE", 30, "提取场景与事件")
    for completed, _ in enumerate(parallel_results(pool, describe_window, plans, workers, cancelled=cancelled), 1):
        if stop.is_set():
            return
        progress("STORY_SCENE", 30 + int(22 * completed / len(plans)), f"提取场景与事件 {completed}/{len(plans)}")



def generate_chapters(database, source, provider, progress, pool, workers, *, cancelled=None):
    duration = source.duration_ms

    def describe_chapter(start):
        end = min(duration, start + 120000)
        with closing(sqlite3.connect(database, timeout=30)) as connection:
            rows = overlap(connection, ("scene", "event"), start, end)
            if end > source.picture_end:
                rows += overlap(connection, ("asr",), max(start, source.picture_end), end)
            check_cancelled(cancelled)
            generated(connection, f"chapter:{start}", "chapter", start, end, provider, LITE,
                      "根据带出处的场景与事件记录，按顺序写章节概要：\n" + "\n".join(row[1] for row in rows),
                      None, [row[0] for row in rows])

    progress("STORY_SCENE", 52, "生成章节概要")
    for _ in parallel_results(pool, describe_chapter, range(0, duration, 120000), workers, cancelled=cancelled):
        pass


def embed_frame(row, provider):
    ident, path = row
    parts = [{"type": "image_url", "image_url": {"url": data_url(path)}}]
    return ident, PACK.pack(*provider.embed(parts, stage="index_embed_frame"))


def embed_pending(database, provider, pool, workers, *, progress=None, stop=None, cancelled=None):
    # The producer has committed these rows before this stage starts. Hold no
    # read cursor or write transaction across a provider call.
    with closing(sqlite3.connect(database, timeout=30)) as db:
        rows = db.execute("SELECT id,asset_path FROM evidence WHERE kind='frame' AND vector IS NULL ORDER BY id").fetchall()
        pending = takewhile(lambda _: not stop.is_set(), rows) if stop is not None else rows
        for completed, (ident, vector) in enumerate(
            parallel_results(pool, lambda row: embed_frame(row, provider), pending, workers, cancelled=cancelled), 1
        ):
            with db:
                db.execute("UPDATE evidence SET vector=?,embedding_model=? WHERE id=? AND vector IS NULL",
                           (vector, EMBED_MODEL, ident))
            if progress and (completed % workers == 0 or completed == len(rows)):
                progress(completed)


def seal(db, source, *, imported=False, embedding_scope=ALL_EVIDENCE):
    if embedding_scope not in {ALL_EVIDENCE, FRAME_ONLY}:
        raise ValueError("未知的证据向量范围")
    if db.execute("PRAGMA integrity_check").fetchone()[0]!="ok":
        raise ValueError("SQLite 证据库完整性检查失败")
    duration=source.duration_ms
    grids={"frame":[(s,min(duration,s+1)) for s in range(source.video_start_ms,source.picture_end,2000)],
           "clip":source.picture_windows(2000,1000),"scene":source.picture_windows(27000,24000),
           "chapter":[(s,min(s+120000,duration)) for s in range(0,duration,120000)]}
    for kind,expected in grids.items():
        actual=list(db.execute("SELECT start_ms,end_ms FROM evidence WHERE kind=? ORDER BY start_ms,end_ms",(kind,)))
        # Previously sealed snapshots used the container end for their final window.
        compatible = (imported and source.video_start_ms == 0 and duration-source.picture_end <= 100
                      and kind in {"clip","scene"} and actual == intervals(duration,
                          2000 if kind=="clip" else 27000,1000 if kind=="clip" else 24000))
        if actual!=expected and not compatible:
            raise ValueError("证据未覆盖原片时间轴："+kind)
    digest=hashlib.sha256()
    groups=Counter()
    vector_rows = 0
    for row in db.execute("SELECT id,kind,start_ms,end_ms,body,asset_path,source,source_ref,embedding_model,vector FROM evidence ORDER BY id"):
        ident,kind,start,end,body,path,_,_,model,vec=row
        if not (0<=start<end<=duration) or (path and not Path(path).is_file()):
            raise ValueError("证据校验失败："+ident)
        if embedding_scope == ALL_EVIDENCE or kind == "frame":
            if model != EMBED_MODEL or len(vec or b"") != PACK.size:
                raise ValueError("证据缺少预期向量：" + ident)
            numbers = np.frombuffer(vec, dtype="<f4")
            if not np.isfinite(numbers).all() or not numbers.any():
                raise ValueError("无效证据向量：" + ident)
            vector_rows += 1
        elif vec is not None or model is not None:
            raise ValueError("非原画帧证据仍含向量：" + ident)
        groups[kind]+=1
        digest.update(json.dumps(row[:-1],ensure_ascii=False,separators=(",",":")).encode())
        if vec is not None:
            digest.update(vec)
    tables = ["constituents", "text_summaries", "audio_review_details"]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='event_observations'").fetchone():
        tables.append("event_observations")
    for table in tables:
        for row in db.execute(f"SELECT * FROM {table} ORDER BY 1,2"):
            digest.update(json.dumps(row,ensure_ascii=False,separators=(",",":")).encode())
    if not groups["event"]:
        raise ValueError("缺少事件证据")
    if not groups["frame"]:
        raise ValueError("缺少可检索的原画帧")
    return {"source_sha256":source.sha256,"index_sha256":digest.hexdigest(),"groups":dict(groups),
            "embedding_scope": embedding_scope, "vector_rows": vector_rows}


class BuildState(TypedDict, total=False):
    segments: list
    captions: list
    words: list
    assets: list
    entity_layer: EntityLayer
    checked: dict


def stage_events(db):
    return tuple(db.execute("SELECT id,start_ms,end_ms,body,vector FROM evidence WHERE kind='event' ORDER BY start_ms,end_ms,id"))


def stage_entities(events, observations, provider, folder, workers, *, dialogue=(), stop=None, cancelled=None):
    check_cancelled(cancelled)
    folder.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        def schedule(job, pending):
            tasks = takewhile(lambda _: stop is None or not stop.is_set(), pending)
            for result in parallel_results(pool, job, tasks, workers, cancelled=cancelled):
                yield result
            if stop is not None and stop.is_set():
                raise InterruptedError("关联证据生成已随建库任务中止")

        try:
            return prepare_entity_layer(events, observations, provider, LITE, folder / "relation-cache.sqlite3",
                                        schedule, dialogue=dialogue)
        except InterruptedError:
            if stop is None or not stop.is_set():
                raise
            return EntityLayer((), (), {})


def build(root, folder, source, provider, progress, *, cancelled=None):
    check_cancelled(cancelled)
    workers = max(1, min(10, int(os.getenv("STORY_GENERATION_WORKERS", "10"))))
    encoders = max(1, min(10, int(os.getenv("STORY_INDEX_WORKERS", "10"))))
    asset_workers = 1 if workers == 1 else max(1, min(10, int(os.getenv("STORY_ASSET_WORKERS", "10"))))
    media = Media(root, {source.film: source}, parallel=max(8, asset_workers))
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "evidence.sqlite3"
    stop = Event()
    chapters_ready = Event()
    with closing(sqlite3.connect(path, timeout=30)) as db:
        db.execute("PRAGMA journal_mode=WAL")
        db.executescript(SCHEMA)
    progress("STORY_ASR", 5, "提取同期原声、字幕与原画素材")

    def transcribe(_state):
        return {"segments": speech(folder, media, source, root, cancelled)}

    def read_captions(_state):
        return {"captions": subtitles(folder, media, source, cancelled)}

    def align(state):
        progress("STORY_SUBTITLE", 12, "按时码对齐转写与字幕，复听疑难对白")
        with closing(sqlite3.connect(path, timeout=30)) as db, ThreadPoolExecutor(max_workers=workers) as pool:
            words = dialogue_rows(db, source, media, provider, state["captions"], state["segments"], pool, workers,
                                  cancelled=cancelled)
        return {"words": words}

    def sample(_state):
        return {"assets": prepare_assets(source, media, asset_workers, cancelled=cancelled)}

    def register(state):
        progress("STORY_FRAME", 20, "关联原画帧、连续短片与同期对白")
        with closing(sqlite3.connect(path, timeout=30)) as db:
            register_assets(db, state["words"], state["assets"])
        return {}

    def report_vectors(finished, total):
        progress("STORY_EMBED", 55 + int(39 * finished / max(1, total)),
                 f"写入原画帧向量 {finished}/{total}")

    def vector_counts():
        with closing(sqlite3.connect(path, timeout=30)) as db:
            return db.execute("SELECT count(vector),count(*) FROM evidence WHERE kind='frame'").fetchone()

    def frame_vectors(_state):
        try:
            finished, total = vector_counts()
            with ThreadPoolExecutor(max_workers=encoders) as pool:
                embed_pending(path, provider, pool, encoders, stop=stop, cancelled=cancelled,
                              progress=lambda n: report_vectors(finished + n, total) if chapters_ready.is_set() else None)
        except Exception:
            stop.set()
            raise
        return {}

    def scenes(_state):
        try:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                generate_windows(path, source, media, provider, progress, pool, workers, stop, cancelled=cancelled)
        except Exception:
            stop.set()
            raise
        return {}

    def chapters(_state):
        if not stop.is_set():
            try:
                with ThreadPoolExecutor(max_workers=workers) as pool:
                    generate_chapters(path, source, provider, progress, pool, workers, cancelled=cancelled)
                chapters_ready.set()
            except Exception:
                stop.set()
                raise
        return {}

    def relation_entities(_state):
        if stop.is_set():
            return {"entity_layer": EntityLayer((), (), {})}
        try:
            with closing(sqlite3.connect(path, timeout=30)) as db:
                events = stage_events(db)
                observed = {event: json.loads(raw) for event, raw in db.execute("SELECT * FROM event_observations")}
                dialogue = ()
                if len(observed) < len(events):
                    dialogue = tuple(db.execute("""SELECT start_ms,end_ms,body FROM evidence
                        WHERE kind IN ('subtitle','asr') ORDER BY start_ms,end_ms,id"""))
            return {"entity_layer": stage_entities(events, observed, provider, folder, encoders, dialogue=dialogue,
                                                    stop=stop, cancelled=cancelled)}
        except Exception:
            stop.set()
            raise

    def audit(state):
        report_vectors(*vector_counts())
        progress("STORY_RELATIONS", 95, "校验人、事、物关系及事件代表向量")
        with closing(sqlite3.connect(path, timeout=30)) as db, db:
            # A pre-upgrade checkpoint may already hold vectors for other evidence types.
            db.execute("""UPDATE evidence SET vector=NULL,embedding_model=NULL,embedding_key=NULL
                          WHERE kind<>'frame' AND (vector IS NOT NULL OR embedding_model IS NOT NULL OR embedding_key IS NOT NULL)""")
            checked = seal(db, source, embedding_scope=FRAME_ONLY)
            frames = tuple(db.execute("SELECT start_ms,vector FROM evidence WHERE kind='frame' ORDER BY start_ms,id"))
            checked["relations"] = assemble_relations(stage_events(db), frames, state["entity_layer"])
            check_cancelled(cancelled)
            values={"ready":"1","source_sha256":source.sha256,"duration_ms":str(source.duration_ms),"embedding_model":EMBED_MODEL,
                    "embedding_scope": FRAME_ONLY,
                    "asr_engine":os.environ.get("STORY_ASR_ENGINE","seed").strip().lower() if source.has_audio else "none",
                    "source_path":str(source.path),"has_audio":str(int(source.has_audio)),"film_title":source.title,
                    "timeline_version":"2","video_start_ms":str(source.video_start_ms),"video_end_ms":str(source.picture_end)}
            db.executemany("INSERT OR REPLACE INTO meta VALUES(?,?)",values.items())
        return {"checked": checked}

    # Nest alignment so it can start while the independent visual sampler is still running.
    dialogue = StateGraph(BuildState)
    dialogue.add_node("transcribe", transcribe)
    dialogue.add_node("read_captions", read_captions)
    dialogue.add_node("align", align)
    dialogue.add_edge(START, "transcribe")
    if workers == 1:
        dialogue.add_edge("transcribe", "read_captions")
        dialogue.add_edge("read_captions", "align")
    else:
        dialogue.add_edge(START, "read_captions")
        dialogue.add_edge(["transcribe", "read_captions"], "align")
    dialogue.add_edge("align", END)

    semantics = StateGraph(BuildState)
    semantics.add_node("scene_events", scenes)
    semantics.add_node("chapters", chapters)
    semantics.add_node("relation_entities", relation_entities)
    semantics.add_edge(START, "scene_events")
    semantics.add_edge("scene_events", "chapters")
    if workers == 1:
        semantics.add_edge("chapters", "relation_entities")
        semantics.add_edge("relation_entities", END)
    else:
        semantics.add_edge("scene_events", "relation_entities")
        semantics.add_edge(["chapters", "relation_entities"], END)

    graph = StateGraph(BuildState)
    # Only return the new outputs from nested graphs: parallel siblings own disjoint fields.
    dialogue_graph = dialogue.compile(name="align_dialogue")
    semantics_graph = semantics.compile(name="derive_scenes")
    def prepare_dialogue(_state):
        return {"words": dialogue_graph.invoke({})["words"]}

    def derive_scenes(_state):
        return {"entity_layer": semantics_graph.invoke({})["entity_layer"]}

    graph.add_node("dialogue", prepare_dialogue)
    graph.add_node("sample", sample)
    graph.add_node("register", register)
    graph.add_node("derive_scenes", derive_scenes)
    graph.add_node("frame_vectors", frame_vectors)
    graph.add_node("audit", audit)
    graph.add_edge(START, "dialogue")
    if workers == 1:
        graph.add_edge("dialogue", "sample")
        graph.add_edge("sample", "register")
        graph.add_edge("derive_scenes", "frame_vectors")
        graph.add_edge("frame_vectors", "audit")
    else:
        graph.add_edge(START, "sample")
        graph.add_edge(["dialogue", "sample"], "register")
        graph.add_edge("register", "frame_vectors")
        graph.add_edge(["frame_vectors", "derive_scenes"], "audit")
    graph.add_edge("register", "derive_scenes")
    graph.add_edge("audit", END)
    result = graph.compile(name="build_evidence").invoke({})
    check_cancelled(cancelled)
    return path, result["checked"]
