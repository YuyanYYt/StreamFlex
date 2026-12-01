import json
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, patch
import wave

import imageio_ffmpeg
import numpy as np

from app.causal import _source, IndexNotReady
from app.causal.media import Media
from app.dialogue import ingest
from app.dialogue.presentation import read_answer, bind_phrases
from app.dialogue.seed_asr import segments_from
from app.story_media import story_source


class StoryRegressionTests(unittest.TestCase):
    def test_late_audio_and_audio_tail_have_independent_timelines(self):
        with TemporaryDirectory() as work:
            root = Path(work)
            source_file = root / "late.mp4"
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),"-loglevel","error","-f","lavfi","-i",
                "color=size=80x60:rate=10:duration=1","-itsoffset","1.75","-f","lavfi","-i",
                "sine=frequency=440:sample_rate=16000:duration=2","-c:v","libx264","-c:a","aac",
                str(source_file)],check=True)
            source = _source(source_file,"晚进入的音轨")
            self.assertEqual(source.picture_end,1000)
            self.assertGreater(source.duration_ms,3600)
            transcript = [{"text":"晚一点","start":2.0,"end":2.5}]
            provider=Mock()
            provider.chat.return_value={"text":"场景","model":"fixture","request_id":"receipt"}
            provider.embed.return_value=[0.125]*2048
            folder=root/"build"
            with patch.dict("os.environ",STORY_ASR_ENGINE="seed"), patch.object(ingest,"subtitles",return_value=[]), \
                    patch("app.dialogue.seed_asr.transcribe",new=AsyncMock(return_value=transcript)):
                stage, result = ingest.build(root,folder,source,provider,lambda *args: None)
            self.assertEqual(result["groups"]["frame"],1)
            with wave.open(str(folder/"audio-16khz.wav")) as audio:
                signal=np.frombuffer(audio.readframes(audio.getnframes()),dtype="<i2")
                self.assertLess(np.abs(signal[:16000]).max(),20)
                self.assertGreater(np.abs(signal[32000:40000]).max(),100)
            with closing(sqlite3.connect(stage)) as db:
                self.assertEqual(db.execute("SELECT start_ms,end_ms FROM evidence WHERE kind='asr'").fetchone(),(2000,2500))
                self.assertEqual(db.execute("SELECT MAX(end_ms) FROM evidence WHERE kind='scene'").fetchone()[0],1000)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM constituents WHERE parent_id='chapter:0' AND child_id='asr:000000'").fetchone()[0],1)

    def test_versioned_remote_question_rejects_other_source(self):
        with TemporaryDirectory() as work, patch("app.story_media._remote_directory",return_value=Path(work)):
            directory=Path(work)
            digest="a"*64
            source=directory/(digest+".mp4")
            source.write_bytes(b"cached")
            (directory/"source.json").write_text(json.dumps({"digest":digest}))
            self.assertEqual(story_source("","https://example.test/film",indexed_only=True,playback_digest=digest),source)
            with self.assertRaises(IndexNotReady):
                story_source("","https://example.test/film",indexed_only=True,playback_digest="b"*64)
            with patch("app.story_media._remote_source",return_value=source) as check:
                story_source("","https://example.test/film",indexed_only=True,revalidate=True)
                check.assert_called_once()

    def test_evidence_links_bind_each_occurrence_and_clean_visible_ids(self):
        body,refs,links=read_answer({"answer_parts":[{"text":"站起来","ref":"E1"},{"text":"，后来再"},
                                                    {"text":"站起来","ref":"E2"},{"text":"。（依据D076、D077）"}]})
        answer=bind_phrases(body,links,[{"id":"C1","refs":["E1"]},{"id":"C5","refs":["E2"]}])
        self.assertEqual(refs,["E1","E2"])
        self.assertEqual(answer,"[站起来](#clip-C1)，后来再[站起来](#clip-C5)。")

    def test_streaming_word_offsets_at_block_boundary(self):
        utterances=[{"text":"你好吗","words":[{"text":"你","start_time":1780,"end_time":1820},
            {"text":"好","start_time":1980,"end_time":2020},{"text":"吗","start_time":2150,"end_time":2200}]}]
        rows=segments_from(utterances,58000,60000,120000)
        self.assertEqual(rows[0]["text"],"好吗")
        self.assertEqual(rows[0]["words"][0]["start"],59.98)

    def test_out_of_range_is_a_viewer_reply(self):
        from fastapi.testclient import TestClient
        from app.main import app, verify_internal_token
        request = dict(media_id="movie",title="影片",local_path="source.mp4",messages=[{"role":"user","content":"发生了什么？"}])
        with patch.dict(app.dependency_overrides, {verify_internal_token: lambda: None}), \
                patch("app.story_media.story_source"), patch("app.dialogue._source", return_value=Mock(duration_ms=60000)), \
                patch("app.dialogue._database_settings", return_value=("", "")), patch("app.dialogue.manifest",return_value={"ready":True}), \
                patch("app.dialogue.Provider") as provider:
            client = TestClient(app)
            for seconds in (60, 999):
                with self.subTest(seconds=seconds):
                    response = client.post("/v1/story-chat", json={**request,"anchor_seconds":seconds})
                    self.assertEqual(response.status_code,200)
                    self.assertIn("超出本视频时长",response.json()["reply"])
                    self.assertEqual(response.json()["citations"],[])
            provider.assert_not_called()
