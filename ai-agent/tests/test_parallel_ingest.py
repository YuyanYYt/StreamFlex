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
from app.dialogue import ingest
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
                    self.assertEqual(len(completed_chapters), 2)
                    return [0.125] * 2048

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
                    path, seal = ingest.build(root, root / f"build-{workers}", source, provider, lambda *_: None)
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
