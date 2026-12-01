"""Build and seal content-addressed evidence for an arbitrary original film."""
from bisect import bisect_left
import asyncio
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from contextlib import closing
from itertools import chain, islice, takewhile
from threading import Event
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
import sys
from uuid import uuid4

import numpy as np

from ..causal.media import Media, intervals
from .alignment import adjacent_pair, differences
from .captions import group_samples, normalize
from .provider import DIMENSIONS, EMBED_MODEL, data_url
from .route import json_object, save
from .schema import SCHEMA

LITE = "doubao-seed-2.1-lite"
EVENT_MODEL = "doubao-seed-evolving"
FINAL_MODEL = "doubao-seed-2.0-mini"
PACK = struct.Struct(f"<{DIMENSIONS}f")


def parallel_results(pool, function, items, limit):
    """Run only a bounded number of pending tasks and refill as workers finish."""
    items = iter(items)
    pending = {pool.submit(function, item) for item in islice(items, limit)}
    try:
        while pending:
            done, _ = wait(pending, return_when=FIRST_COMPLETED)
            # Read the completed batch before launching more work, so a failure stops new requests.
            results = [future.result() for future in done]
            pending.difference_update(done)
            pending.update(pool.submit(function, item) for item in islice(items, len(done)))
            yield from results
    finally:
        for future in pending:
            future.cancel()


def subtitles(folder, media, source):
    cached = folder / "subtitles.json"
    if cached.exists():
        return json.loads(cached.read_text())
    work = folder / "subtitle-frames"
    work.mkdir(exist_ok=True)
    subprocess.run([media.ffmpeg, "-nostdin", "-v", "error", "-y", "-i", str(source.path),
                    "-map", "0:v:0", "-vf", "fps=5:start_time=0,scale='min(1280,iw)':-2",
                    "-q:v", "3", "-start_number", "0", str(work / "%09d.jpg")], check=True)
    images = sorted(work.glob("*.jpg"))
    if not images:
        images = [media.frame(source.film, 0)]
    listing = folder / "ocr-input.txt"
    listing.write_text("\n".join(map(str, images))+"\n")
    swift = Path(__file__).with_name("read_frames.swift")
    binary = folder.parent / ("vision-" + hashlib.sha256(swift.read_bytes()).hexdigest()[:16])
    if not binary.exists():
        staged = binary.with_suffix("." + uuid4().hex)
        subprocess.run(["swiftc", "-parse-as-library", "-O", str(swift), "-o", str(staged)], check=True)
        staged.replace(binary)
    output = folder / ("ocr-" + uuid4().hex + ".jsonl")
    subprocess.run([str(binary), str(listing), str(output)], check=True)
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


def speech(folder, media, source, root):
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
            rows=asyncio.run(seed_asr.transcribe(folder))
            save(target,{"model":seed_asr.MODEL,"segments":rows})
            return rows
        checkpoint = os.environ.get("STORY_WHISPER_MODEL") or str(root / "models/whisper-turbo-4bit")
        if not Path(checkpoint).is_dir() and not os.environ.get("STORY_WHISPER_MODEL"):
            checkpoint = "mlx-community/whisper-large-v3-turbo-4bit"
        subprocess.run([os.getenv("STORY_WHISPER_PYTHON") or sys.executable,
                        str(Path(__file__).with_name("whisper_worker.py")), str(folder), checkpoint], check=True)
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
    with db:
        save_row(db, ident, kind, start, end, body, path if kind=="scene" else "", reply["model"], ident)
        db.execute("INSERT INTO text_summaries VALUES(?,?,?,?)", (ident,reply["model"],reply["request_id"],body))
        link(db, ident, children)
    return body


def dialogue_rows(db, source, media, provider, captions, segments, pool, workers):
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
        ident, start, end, refs = target
        path = media.asr_audio(source.film, start, end)
        reply = provider.chat(
            LITE,
            "只复听这段原声，逐字记录。返回 JSON，含 transcript、clarity（clear/partial/inaudible）、uncertainty。听不清的字保留未知。",
            stage="offline_conflict_audio", audio=path, low=True,
        )
        data = json_object(reply["text"])
        if data.get("clarity") not in {"clear","partial","inaudible"} or not isinstance(data.get("transcript"), str):
            raise ValueError("原声复听未返回有效记录")
        return ident, start, end, refs, path, reply, data

    for ident, start, end, refs, path, reply, data in parallel_results(pool, listen, pending_reviews, workers):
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


def prepare_assets(source, media, workers):
    film, duration = source.film, source.duration_ms
    frames = (("frame", start, min(duration, start + 1))
              for start in range(source.video_start_ms, source.picture_end, 2000))
    clips = (("clip", start, end) for start, end in source.picture_windows(2000, 1000))

    def make_asset(spec):
        kind, start, end = spec
        path = media.frame(film, start) if kind == "frame" else media.embedding_video(film, start, end)
        return kind, start, end, path

    tasks = chain(frames, clips)
    if workers == 1:
        return list(map(make_asset, tasks))
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(parallel_results(pool, make_asset, tasks, workers))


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

def generate_windows(database, source, media, provider, progress, pool, workers, raw_vectors):
    film, duration = source.film, source.duration_ms

    def describe_window(window):
        # A SQLite connection belongs to one thread. generated() holds a transaction only for its writes.
        start, end = window
        with closing(sqlite3.connect(database, timeout=30)) as connection:
            rows = overlap(connection, ("subtitle", "asr"), start, end)
            refs = [row[0] for row in rows] + [row[0] for row in overlap(connection, ("frame",), start, end)]
            path = media.cut(film, start, end, index=True).video
            text = "\n".join(row[1] for row in rows)
            scene = generated(connection, f"scene:{start}", "scene", start, end, provider, LITE,
                              "按先后概述原画中可见的人物与行动，标出不确定的说话人。同期文字：\n" + text, path, refs)
            generated(connection, f"event:{start}", "event", start, end, provider, EVENT_MODEL,
                      "提取本段可核实的事件、行动人和对象，保留关键原词。同期场景记录：\n" + scene,
                      path, [f"scene:{start}", *refs])

    plans = source.picture_windows(27000, 24000)
    progress("STORY_SCENE", 30, "提取场景与事件")
    for completed, _ in enumerate(parallel_results(pool, describe_window, plans, workers), 1):
        if raw_vectors is not None and raw_vectors.done():
            raw_vectors.result()
        progress("STORY_SCENE", 30 + int(22 * completed / len(plans)), f"提取场景与事件 {completed}/{len(plans)}")

    def describe_chapter(start):
        end = min(duration, start + 120000)
        with closing(sqlite3.connect(database, timeout=30)) as connection:
            rows = overlap(connection, ("scene", "event"), start, end)
            if end > source.picture_end:
                rows += overlap(connection, ("asr",), max(start, source.picture_end), end)
            generated(connection, f"chapter:{start}", "chapter", start, end, provider, LITE,
                      "根据带出处的场景与事件记录，按顺序写章节概要：\n" + "\n".join(row[1] for row in rows),
                      None, [row[0] for row in rows])

    progress("STORY_SCENE", 52, "生成章节概要")
    for _ in parallel_results(pool, describe_chapter, range(0, duration, 120000), workers):
        pass


def embed_row(row, provider):
    ident,kind,body,path=row
    parts=[]
    if body and kind!="frame":
        parts.append({"type":"text","text":body})
    if kind=="frame":
        parts.append({"type":"image_url","image_url":{"url":data_url(path)}})
    elif kind in {"clip","scene"}:
        parts.append({"type":"video_url","video_url":{"url":data_url(path),"fps":4 if kind=="clip" else 1,
                      "min_frames":5,"min_frame_tokens":64,"max_frame_tokens":256}})
    return ident,PACK.pack(*provider.embed(parts,stage="index_embed_"+kind))


def embed_pending(database, provider, pool, workers, *, raw_only=False, progress=None, stop=None):
    # The producer has committed these rows before this stage starts. Hold no
    # read cursor or write transaction across a provider call.
    with closing(sqlite3.connect(database, timeout=30)) as db:
        sql = "SELECT id,kind,body,asset_path FROM evidence WHERE vector IS NULL"
        if raw_only:
            sql += " AND kind IN ('subtitle','asr','frame','clip')"
        rows = db.execute(sql + " ORDER BY id").fetchall()
        pending = takewhile(lambda _: not stop.is_set(), rows) if stop is not None else rows
        for completed, (ident, vector) in enumerate(
            parallel_results(pool, lambda row: embed_row(row, provider), pending, workers), 1
        ):
            with db:
                db.execute("UPDATE evidence SET vector=?,embedding_model=? WHERE id=? AND vector IS NULL",
                           (vector, EMBED_MODEL, ident))
            if progress and (completed % workers == 0 or completed == len(rows)):
                progress(completed)


def seal(db, source, *, imported=False):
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
    for row in db.execute("SELECT id,kind,start_ms,end_ms,body,asset_path,source,source_ref,embedding_model,vector FROM evidence ORDER BY id"):
        ident,kind,start,end,body,path,_,_,model,vec=row
        if not (0<=start<end<=duration) or (path and not Path(path).is_file()) or model!=EMBED_MODEL or len(vec or b"")!=PACK.size:
            raise ValueError("证据校验失败："+ident)
        numbers=np.frombuffer(vec,dtype="<f4")
        if not np.isfinite(numbers).all() or not numbers.any():
            raise ValueError("无效证据向量："+ident)
        groups[kind]+=1
        digest.update(json.dumps(row[:-1],ensure_ascii=False,separators=(",",":")).encode())
        digest.update(vec)
    for table in ("constituents","text_summaries","audio_review_details"):
        for row in db.execute(f"SELECT * FROM {table} ORDER BY 1,2"):
            digest.update(json.dumps(row,ensure_ascii=False,separators=(",",":")).encode())
    if not groups["event"]:
        raise ValueError("缺少事件证据")
    return {"source_sha256":source.sha256,"index_sha256":digest.hexdigest(),"groups":dict(groups)}


def build(root, folder, source, provider, progress):
    media=Media(root,{source.film:source})
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/"evidence.sqlite3"
    generation_workers = max(1, min(16, int(os.getenv("STORY_GENERATION_WORKERS", "6"))))
    embedding_workers = max(1, min(16, int(os.getenv("STORY_INDEX_WORKERS", "3"))))
    with ThreadPoolExecutor(max_workers=max(generation_workers, embedding_workers, 3)) as pool, \
            closing(sqlite3.connect(path)) as db:
        db.executescript(SCHEMA)
        if generation_workers == 1:
            progress("STORY_ASR", 5, "提取同期语音与词级时码")
            segments = speech(folder, media, source, root)
            progress("STORY_SUBTITLE", 12, "按时间轴识别原画字幕")
            captions = subtitles(folder, media, source)
        else:
            progress("STORY_ASR", 5, "并行处理原声、字幕、原画帧与短片")
            asr_task = pool.submit(speech, folder, media, source, root)
            ocr_task = pool.submit(subtitles, folder, media, source)
            assets_task = pool.submit(prepare_assets, source, media, min(4, generation_workers))
            segments, captions = asr_task.result(), ocr_task.result()
        progress("STORY_SUBTITLE", 12, "按时码对齐转写与字幕，复听疑难对白")
        words = dialogue_rows(db, source, media, provider, captions, segments, pool, generation_workers)
        progress("STORY_FRAME", 20, "关联原画帧、连续短片与同期对白")
        assets = prepare_assets(source, media, 1) if generation_workers == 1 else assets_task.result()
        register_assets(db, words, assets)
        def vector_counts():
            return db.execute("SELECT count(embedding_model),count(*) FROM evidence").fetchone()

        def report_vectors(finished, total):
            progress("STORY_EMBED", 55 + int(39 * finished / max(1, total)),
                     f"写入多模态证据向量 {finished}/{total}")

        if generation_workers == 1:
            generate_windows(path, source, media, provider, progress, pool, 1, None)
        else:
            # Raw evidence is immutable here. Keep its encoder separate from the
            # scene workers so neither executor can wait on its own queued tasks.
            with ThreadPoolExecutor(max_workers=embedding_workers) as encoders, ThreadPoolExecutor(max_workers=1) as stage:
                stop = Event()
                raw_vectors = stage.submit(embed_pending, path, provider, encoders, embedding_workers,
                                          raw_only=True, stop=stop)
                try:
                    generate_windows(path, source, media, provider, progress, pool, generation_workers, raw_vectors)
                    previous = None
                    while not raw_vectors.done():
                        counts = vector_counts()
                        if counts != previous:
                            report_vectors(*counts)
                            previous = counts
                        wait((raw_vectors,), timeout=5)
                    raw_vectors.result()
                finally:
                    stop.set()
        finished, total = vector_counts()
        report_vectors(finished, total)
        embed_pending(path, provider, pool, embedding_workers,
                      progress=lambda added: report_vectors(finished + added, total))
        checked=seal(db,source)
        with db:
            values={"ready":"1","source_sha256":source.sha256,"duration_ms":str(source.duration_ms),"embedding_model":EMBED_MODEL,
                    "asr_engine":os.environ.get("STORY_ASR_ENGINE","seed").strip().lower() if source.has_audio else "none",
                    "source_path":str(source.path),"has_audio":str(int(source.has_audio)),"film_title":source.title,
                    "timeline_version":"2","video_start_ms":str(source.video_start_ms),"video_end_ms":str(source.picture_end)}
            db.executemany("INSERT OR REPLACE INTO meta VALUES(?,?)",values.items())
    return path,checked
