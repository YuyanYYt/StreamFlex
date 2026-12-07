import asyncio
import hashlib
import json
import time
import wave
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import UTC, datetime
from email.utils import format_datetime
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from threading import Barrier, Event, Lock
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, call, patch

import httpx
from websockets.datastructures import Headers
from websockets.exceptions import ConnectionClosedError, InvalidStatus
from websockets.http11 import Response

from app.causal.media import Source
from app.dialogue import ingest, seed_asr
from app.dialogue import provider as provider_module


class ParallelIngestTests(unittest.TestCase):
    def test_index_embedding_respects_cooldown_and_retries_the_same_request(self):
        with TemporaryDirectory() as temp:
            calls = []
            now = 100.0

            def sleep(seconds):
                nonlocal now
                now += seconds

            def respond(request):
                calls.append((now, request.content))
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
                    patch.multiple(provider_module, _index_embedding_gap=0.4, _next_index_embedding=0.0,
                                   _index_embedding_generation=0, _index_embedding_cooldown_until=0.0), \
                    patch.object(provider_module.time, "monotonic", side_effect=lambda: now), \
                    patch.object(provider_module.time, "sleep", side_effect=sleep), \
                    patch.object(provider_module.random, "uniform", return_value=0):
                provider.http = client
                self.assertEqual(len(provider.embed([{"type": "text", "text": "对白"}], stage="index_embed_asr")), 2048)
                self.assertAlmostEqual(provider_module._index_embedding_gap, 0.6 * 0.92)
            self.assertEqual([stamp for stamp, _ in calls], [100.0, 108.0])
            self.assertEqual(calls[0][1], calls[1][1])

    def test_embedding_429_burst_recovers_only_with_fresh_successes(self):
        limiter = provider_module
        with patch.multiple(limiter, _index_embedding_gap=0.4, _next_index_embedding=0.0,
                            _index_embedding_generation=0, _index_embedding_cooldown_until=0.0), \
                patch.object(limiter.time, "monotonic", return_value=100.0) as clock:
            with limiter._index_embedding_slot() as first:
                clock.return_value = 101.0
                with limiter._index_embedding_slot() as second:
                    self.assertEqual(first, second)
            limiter._defer_index_embedding(6, first)
            limiter._defer_index_embedding(8, second)
            self.assertAlmostEqual(limiter._index_embedding_gap, 0.6)
            self.assertEqual(limiter._next_index_embedding, 109.0)
            clock.return_value = 110.0
            limiter._recover_index_embedding(second)
            self.assertAlmostEqual(limiter._index_embedding_gap, 0.6)
            with limiter._index_embedding_slot() as fresh:
                self.assertNotEqual(fresh, second)
            # A delayed 429 can still extend the cooldown by its Retry-After.
            limiter._defer_index_embedding(5, second)
            limiter._recover_index_embedding(fresh)
            self.assertAlmostEqual(limiter._index_embedding_gap, 0.6)
            clock.return_value = 115.0
            with limiter._index_embedding_slot() as fresh:
                limiter._recover_index_embedding(fresh)
            self.assertAlmostEqual(limiter._index_embedding_gap, 0.6 * 0.92)

    def test_offline_chat_retries_account_rate_limit_for_each_index_stage(self):
        for stage in ("index_scene", "index_event", "index_chapter"):
            with self.subTest(stage=stage):
                calls = []

                def respond(request):
                    calls.append(request.content)
                    if len(calls) == 1:
                        deadline = format_datetime(datetime.fromtimestamp(110.0, UTC), usegmt=True)
                        return httpx.Response(429, headers={"Retry-After": deadline},
                                              json={"error": {"code": "AccountRateLimitExceeded"}})
                    return httpx.Response(200, json={"model": "doubao-seed-2-1-lite-260915",
                        "choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]})

                provider = provider_module.Provider.__new__(provider_module.Provider)
                provider._record = Mock()
                with httpx.Client(transport=httpx.MockTransport(respond)) as provider.http, \
                        patch.object(provider_module.time, "time", return_value=100.0), \
                        patch.object(provider_module.time, "sleep") as sleep, \
                        patch.object(provider_module.random, "uniform", return_value=0):
                    self.assertEqual(provider.chat(ingest.LITE, "测试", stage=stage)["text"], "ok")
                sleep.assert_called_once_with(10.0)
                self.assertEqual(len(calls), 2)
                self.assertEqual(calls[0], calls[1])

    def test_offline_chat_has_a_bounded_retry_budget_and_skips_hard_quota(self):
        for code, retry_after, expected_attempts in (
                ("AccountRateLimitExceeded", "2", 4),
                ("QuotaExceeded", "2", 1),
                ("AccountRateLimitExceeded", "180", 1)):
            with self.subTest(code=code, retry_after=retry_after):
                respond = Mock(side_effect=lambda _request: httpx.Response(
                    429, headers={"Retry-After": retry_after}, json={"error": {"code": code}}))
                provider = provider_module.Provider.__new__(provider_module.Provider)
                provider._record = Mock()
                with httpx.Client(transport=httpx.MockTransport(respond)) as provider.http, \
                        patch.object(provider_module.time, "sleep") as sleep, \
                        patch.object(provider_module.random, "uniform", return_value=0):
                    with self.assertRaises(provider_module.ArkError) as raised:
                        provider.chat(ingest.LITE, "测试", stage="index_scene")
                self.assertEqual(raised.exception.code, code)
                self.assertEqual(respond.call_count, expected_attempts)
                self.assertEqual(sleep.call_args_list, [call(delay) for delay in (5, 10, 20)[:expected_attempts - 1]])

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
                        if tag == "scene-0":
                            self.assertIn("字幕：同期字幕", prompt)
                            self.assertIn("原声：同期原声", prompt)
                        with lock:
                            events.add(tag)
                    if stage == "index_chapter":
                        self.assertEqual(len(events), len(windows))
                        if chapter_tasks:
                            chapter_tasks.wait(timeout=10)
                        with lock:
                            completed_chapters.append(stage)
                    body = f"{stage}:{tag}"
                    if stage == "index_event":
                        body = json.dumps({"description": body, "entities": []})
                    return {"text": body, "model": "fixture", "request_id": f"{stage}:{tag}"}

                def embed(_parts, *, stage):
                    self.assertEqual(stage, "index_embed_frame")
                    self.assertEqual([part["type"] for part in _parts], ["image_url"])
                    nonlocal first_embed
                    if workers == 1:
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
                    total = seal["groups"]["frame"]
                    self.assertEqual(seal["vector_rows"], total)
                    self.assertEqual(provider.embed.call_count, total)
                    self.assertEqual(messages[-2], ("STORY_EMBED", 94, f"写入原画帧向量 {total}/{total}"))
                    self.assertEqual(messages[-1][:2], ("STORY_RELATIONS", 95))
                    self.assertEqual(len(seal["relations"].events), len(windows))
                    if workers == 1:
                        with closing(sqlite3.connect(path)) as db, db:
                            db.execute("UPDATE evidence SET vector=?,embedding_model=? WHERE id='caption:0'",
                                       (ingest.PACK.pack(*([0.125] * 2048)), ingest.EMBED_MODEL))
                            db.execute("UPDATE evidence SET vector=NULL,embedding_model=NULL WHERE id='frame:0'")
                        _, resumed = ingest.build(root, path.parent, source, provider, lambda *_: None)
                        self.assertEqual(resumed, seal)
                        self.assertEqual(provider.embed.call_count, total + 1)
                with closing(sqlite3.connect(path)) as db:
                    self.assertEqual(list(db.execute("SELECT kind,count(*) FROM evidence WHERE vector IS NOT NULL GROUP BY kind")),
                                     [("frame", total)])
                    links = list(db.execute("SELECT parent_id,child_id FROM constituents ORDER BY 1,2"))
                    self.assertIn(("scene:0", "asr:000000"), links)
                    self.assertIn(("scene:0", "caption:0"), links)
                    self.assertIn(("clip:0", "asr:000000"), links)
                    self.assertIn(("chapter:120000", f"event:{windows[-1][0]}"), links)
                    for start, _ in windows:
                        self.assertIn((f"event:{start}", f"scene:{start}"), links)
                return seal

            self.assertEqual(build_fixture(1), build_fixture(10))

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
                    if workers > 1 and start == 0:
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
            parallel = asyncio.run(run(10))
            self.assertEqual(serial, parallel)
            self.assertEqual([w["text"] for s in parallel for w in s["words"]], list(map(str, range(122))))
            self.assertEqual(sorted((start, h) for n, start, h in calls if n == 1),
                             sorted((start, h) for n, start, h in calls if n == 10))
            completion_order = [start for n, start, _ in calls if n == 10]
            self.assertLess(completion_order.index(58), completion_order.index(0))

    def test_single_speech_block_retries_rate_limit_handshake_failure_and_timeout(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            with wave.open(str(folder / "audio-16khz.wav"), "wb") as track:
                track.setparams((1, 2, seed_asr.RATE, 0, "NONE", ""))
                track.writeframes(b"\x00\x00" * seed_asr.RATE)
            failures_then_reply = [
                InvalidStatus(Response(429, "rate limit", Headers({"Retry-After": "8"}))),
                InvalidStatus(Response(503, "service unavailable", Headers())),
                TimeoutError(),
                {"utterances": []},
            ]
            with patch.dict("os.environ", ARK_API_KEY="test", STORY_ASR_WORKERS="10"), \
                    patch.object(seed_asr, "_speech_slots", seed_asr._SpeechCapacity()), \
                    patch.object(seed_asr, "recognize", new_callable=AsyncMock, side_effect=failures_then_reply) as recognize, \
                    patch.object(seed_asr.asyncio, "sleep", new_callable=AsyncMock) as sleep, \
                    patch.object(provider_module.random, "uniform", return_value=0):
                self.assertEqual(asyncio.run(seed_asr.transcribe(folder)), [])
                self.assertEqual(asyncio.run(seed_asr.transcribe(folder)), [])
            self.assertEqual(recognize.await_count, 4)
            self.assertTrue(all(request == recognize.await_args for request in recognize.await_args_list))
            self.assertEqual(sleep.await_args_list, [call(8.0), call(2), call(4)])
            self.assertTrue((folder / "seed-asr-blocks" / f"0-{seed_asr.RATE}.json").exists())

    def test_speech_burst_yields_capacity_to_already_streaming_blocks(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            with wave.open(str(folder / "audio-16khz.wav"), "wb") as track:
                track.setparams((1, 2, seed_asr.RATE, 0, "NONE", ""))
                track.writeframes(b"\x00\x00" * (301 * seed_asr.RATE))
            streaming = refused = 0

            async def recognize(_pcm, _key):
                nonlocal streaming, refused
                if streaming == 2:
                    refused += 1
                    await asyncio.sleep(0)
                    raise InvalidStatus(Response(429, "stream capacity", Headers()))
                streaming += 1
                try:
                    await asyncio.sleep(0.02)
                    return {"utterances": []}
                finally:
                    streaming -= 1

            with patch.dict("os.environ", ARK_API_KEY="test", STORY_ASR_WORKERS="10"), \
                    patch.object(seed_asr, "_speech_slots", seed_asr._SpeechCapacity()), \
                    patch.object(seed_asr, "recognize", side_effect=recognize), \
                    patch.object(seed_asr, "retry_delay", return_value=0.001):
                self.assertEqual(asyncio.run(seed_asr.transcribe(folder)), [])
            self.assertGreater(refused, 0)
            self.assertEqual(len(list((folder / "seed-asr-blocks").glob("*.json"))), 6)

    def test_speech_resume_reuses_good_blocks_after_persistent_disconnect(self):
        with TemporaryDirectory() as temp:
            folder = Path(temp)
            with wave.open(str(folder / "audio-16khz.wav"), "wb") as track:
                track.setparams((1, 2, seed_asr.RATE, 0, "NONE", ""))
                track.writeframes(b"\x00\x00" * (58 * seed_asr.RATE) + b"\x01\x00" * (3 * seed_asr.RATE))
            calls = []
            connected = False

            async def recognize(pcm, _key):
                calls.append(pcm[0])
                if pcm[0] and not connected:
                    raise ConnectionClosedError(None, None)
                return {"utterances": []}

            with patch.dict("os.environ", ARK_API_KEY="test", STORY_ASR_WORKERS="10"), \
                    patch.object(seed_asr, "recognize", side_effect=recognize), \
                    patch.object(seed_asr.asyncio, "sleep", new_callable=AsyncMock):
                with self.assertRaises(ConnectionClosedError):
                    asyncio.run(seed_asr.transcribe(folder))
                self.assertEqual(calls.count(0), 1)
                self.assertEqual(calls.count(1), seed_asr.MAX_ATTEMPTS)
                connected = True
                calls.clear()
                self.assertEqual(asyncio.run(seed_asr.transcribe(folder)), [])
            self.assertEqual(calls, [1])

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
