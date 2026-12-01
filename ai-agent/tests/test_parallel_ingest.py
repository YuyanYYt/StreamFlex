import asyncio
import hashlib
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Lock
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx

from app.causal.media import Source
from app.dialogue import ingest, seed_asr
from app.dialogue import provider as provider_module


class ParallelIngestTests(unittest.TestCase):
    def test_index_embedding_respects_cooldown_and_retries_the_same_request(self):
        with TemporaryDirectory() as temp:
            calls = []

            def respond(request):
                calls.append(request.content)
                if len(calls) == 1:
                    return httpx.Response(429, headers={"Retry-After": "8"}, json={
                        "error": {"code": "AccountRateLimitExceeded", "message": "Requests are too frequent."},
                    })
                return httpx.Response(200, json={
                    "model": provider_module.EMBED_MODEL,
                    "data": [{"embedding": [0.125] * 2048}],
                })

            provider = provider_module.Provider.__new__(provider_module.Provider)
            provider.log_path = Path(temp) / "requests.jsonl"
            provider.lock = Lock()
            with httpx.Client(transport=httpx.MockTransport(respond)) as client, \
                    patch.object(provider_module, "_await_index_embedding_slot") as await_slot, \
                    patch.object(provider_module, "_defer_index_embedding") as defer:
                provider.http = client
                self.assertEqual(len(provider.embed([{"type": "text", "text": "对白"}], stage="index_embed_asr")), 2048)
            self.assertEqual(await_slot.call_count, 2)
            defer.assert_called_once_with(8)
            self.assertEqual(calls[0], calls[1])

    def test_parallel_build_preserves_the_serial_evidence_and_dependencies(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            original = root / "source.mp4"
            original.touch()
            source = Source("film", "并行测试", original, "same-sha", 125000, True)
            windows = source.picture_windows(27000, 24000)
            captions = [{
                "evidence_id": "caption:0", "start_ms": 200, "end_ms": 800, "text": "同期字幕",
                "asset_path": original, "frame_ms": 200, "agreeing_frames": 3, "observed_frames": 3,
            }]
            transcript = [{
                "text": "同期原声", "start": 1.0, "end": 2.0,
                "words": [{"text": "同期原声", "start": 1.0, "end": 2.0}],
            }]
            for start, _ in windows:
                (root / f"scene-{start}.mp4").touch()

            def build_fixture(workers):
                source_tasks = Barrier(3) if workers > 1 else None
                scene_tasks = Barrier(2) if workers > 1 else None
                raw_and_scene = Barrier(2) if workers > 1 else None
                first_embed = True
                chapter_tasks = Barrier(2) if workers > 1 else None
                audio_finished = Event()
                captions_finished = Event()
                lock = Lock()
                events = set()
                completed_chapters = []

                def transcribe(*_args):
                    if source_tasks:
                        source_tasks.wait(timeout=10)
                    audio_finished.set()
                    return transcript

                def read_captions(*_args):
                    if source_tasks:
                        source_tasks.wait(timeout=10)
                    captions_finished.set()
                    return captions

                def first_frame(_film, start):
                    if source_tasks and start == 0:
                        source_tasks.wait(timeout=10)
                    return original

                def reply(_model, prompt, *, stage, low, video=None):
                    self.assertTrue(low)
                    self.assertTrue(audio_finished.is_set() and captions_finished.is_set())
                    tag = video.stem if video else ""
                    if stage == "index_scene" and raw_and_scene and tag == "scene-0":
                        raw_and_scene.wait(timeout=10)
                    if stage == "index_scene" and scene_tasks and tag in ("scene-0", "scene-24000"):
                        scene_tasks.wait(timeout=10)
                    if stage == "index_event":
                        self.assertIn(f"index_scene:{tag}", prompt)
                        with lock:
                            events.add(tag)
                    if stage == "index_chapter":
                        self.assertEqual(len(events), len(windows))
                        if chapter_tasks:
                            chapter_tasks.wait(timeout=10)
                        with lock:
                            completed_chapters.append(stage)
                    return {"text": f"{stage}:{tag}", "model": "fixture", "request_id": f"{stage}:{tag}"}

                def embed(_parts, *, stage):
                    self.assertTrue(stage.startswith("index_embed_"))
                    nonlocal first_embed
                    if workers == 1 or stage in {"index_embed_event", "index_embed_chapter", "index_embed_scene"}:
                        self.assertEqual(len(completed_chapters), 2)
                    elif first_embed:
                        first_embed = False
                        raw_and_scene.wait(timeout=10)
                    value = hashlib.sha256(repr(_parts).encode()).digest()[0] + 1
                    return [value / 256] * 2048

                media = Mock()
                media.frame.side_effect = first_frame
                media.embedding_video.return_value = original
                media.cut.side_effect = lambda _film, start, _end, **_kw: SimpleNamespace(video=root / f"scene-{start}.mp4")
                provider = Mock()
                provider.chat.side_effect = reply
                provider.embed.side_effect = embed
                with patch.dict("os.environ", STORY_GENERATION_WORKERS=str(workers), STORY_INDEX_WORKERS="1"), \
                        patch.object(ingest, "Media", return_value=media), \
                        patch.object(ingest, "speech", side_effect=transcribe), \
                        patch.object(ingest, "subtitles", side_effect=read_captions):
                    messages = []
                    path, seal = ingest.build(root, root / f"build-{workers}", source, provider,
                                              lambda stage, pct, detail: messages.append((stage, pct, detail)))
                    self.assertEqual([pct for _, pct, _ in messages], sorted(pct for _, pct, _ in messages))
                    total = sum(seal["groups"].values())
                    self.assertEqual(messages[-1], ("STORY_EMBED", 94, f"写入多模态证据向量 {total}/{total}"))
                with closing(sqlite3.connect(path)) as db:
                    links = list(db.execute("SELECT parent_id,child_id FROM constituents ORDER BY 1,2"))
                    self.assertIn(("scene:0", "asr:000000"), links)
                    self.assertIn(("scene:0", "caption:0"), links)
                    self.assertIn(("clip:0", "asr:000000"), links)
                    self.assertIn(("chapter:120000", f"event:{windows[-1][0]}"), links)
                    for start, _ in windows:
                        self.assertIn((f"event:{start}", f"scene:{start}"), links)
                return seal

            self.assertEqual(build_fixture(1), build_fixture(6))

    def test_speech_block_order_and_overlap_match_serial_with_reverse_completion(self):
        with TemporaryDirectory() as temp:
            base = Path(temp)
            duration = 122 * seed_asr.RATE
            # Distinct samples on either side of each seam detect wrong offsets.
            pcm = b"".join(bytes((t, 0)) * seed_asr.RATE for t in range(122))
            calls = []
            async def run(workers):
                folder = base / str(workers)
                folder.mkdir()
                with wave.open(str(folder / "audio-16khz.wav"), "wb") as track:
                    track.setparams((1, 2, seed_asr.RATE, duration, "NONE", ""))
                    track.writeframes(pcm)
                submitted = asyncio.Event()
                async def recognize(part, _key):
                    start = part[0]
                    if workers == 2 and start == 0:
                        await asyncio.wait_for(submitted.wait(), 2)
                    elif start == 58:
                        submitted.set()
                    calls.append((workers, start, hashlib.sha256(part).hexdigest()))
                    words = [{"start_time": i * 1000, "end_time": i * 1000 + 500, "text": str(start+i)}
                             for i in range(len(part)//(2*seed_asr.RATE))]
                    return {"utterances": [{"words": words, "text": "".join(w["text"] for w in words)}]}
                with patch.dict("os.environ", ARK_API_KEY="test", STORY_ASR_WORKERS=str(workers)), \
                     patch.object(seed_asr, "recognize", side_effect=recognize):
                    return await seed_asr.transcribe(folder)
            serial = asyncio.run(run(1))
            parallel = asyncio.run(run(2))
            self.assertEqual(serial, parallel)
            self.assertEqual([w["text"] for s in parallel for w in s["words"]], list(map(str, range(122))))
            self.assertEqual(sorted((start, h) for n, start, h in calls if n == 1),
                             sorted((start, h) for n, start, h in calls if n == 2))
            self.assertEqual([start for n, start, _ in calls if n == 2], [58, 0, 118])

    def test_offline_http_capacity_is_shared_with_other_film_builds(self):
        lock = Lock()
        entered = Event()
        release = Event()
        active = peak = 0
        def transport(request):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
                if active == 6:
                    entered.set()
            try:
                if not release.wait(3):
                    raise AssertionError("requests did not reach shared limit")
                return httpx.Response(200, json={"model": "doubao-seed-2-1-lite-260915",
                    "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]})
            finally:
                with lock:
                    active -= 1
        with TemporaryDirectory() as temp, httpx.Client(transport=httpx.MockTransport(transport)) as client:
            def make_request(i):
                provider = provider_module.Provider.__new__(provider_module.Provider)
                provider.log_path = Path(temp)/f"{i}.jsonl"
                provider.http = client
                provider.lock = Lock()
                return provider.chat(ingest.LITE, "同一输入", stage="index_scene")
            with ThreadPoolExecutor(max_workers=10) as pool:
                futures = [pool.submit(make_request, i) for i in range(10)]
                try:
                    self.assertTrue(entered.wait(2))
                    time.sleep(0.02)
                    self.assertEqual(peak, 6)
                finally:
                    release.set()
                self.assertEqual([f.result()["text"] for f in futures], ["ok"]*10)
                self.assertEqual(peak, 6)
