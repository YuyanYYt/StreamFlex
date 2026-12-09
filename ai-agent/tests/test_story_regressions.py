import hashlib
import json
from contextlib import closing
from pathlib import Path
import sqlite3
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4
import wave

import imageio_ffmpeg
import numpy as np

from app.causal import _source, IndexNotReady
from app.causal.media import Media
from app import dialogue, main
from app.dialogue import ingest
from app.models import StoryChatRequest
from app.dialogue.presentation import read_answer, bind_phrases, dialogue_phrase_span, matches_viewer_language, phrase_ranges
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
            provider.chat.side_effect = lambda *_args, stage, **_kwargs: {
                "text": json.dumps({"description": "事件", "entities": []}) if stage == "index_event" else "场景",
                "model": "fixture", "request_id": "receipt",
            }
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

    def test_registered_and_legacy_story_runs_publish_to_distinct_directories(self):
        with TemporaryDirectory() as work:
            root = Path(work).resolve()
            clip = root / "fixture.mp4"
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-loglevel", "error", "-f", "lavfi", "-i",
                            "color=size=64x64:rate=5:duration=1", "-c:v", "libx264", str(clip)],
                           check=True, timeout=10)
            sha = hashlib.sha256(clip.read_bytes()).hexdigest()
            trace_id = str(uuid4())
            version = {"version_key": "v1", "evidence_version": "v1", "relation_graph": None}
            for registered in (True, False):
                request = StoryChatRequest(mediaId="fixture", title="色块", localPath=str(clip),
                                           messages=[{"role": "user", "content": "画面是什么？"}],
                                           **({"runId": trace_id} if registered else {}))

                def reply(_database, _video, _question, _model, folder, _provider, **kwargs):
                    self.assertEqual(folder.parent, root / "dialogue-answers" / sha)
                    self.assertTrue(folder.is_dir())
                    if registered:
                        self.assertEqual(folder.name, trace_id)
                        self.assertEqual((root / "dialogue-live" / trace_id).read_bytes(), sha.encode("ascii"))
                    else:
                        self.assertEqual(folder.name, UUID(hex=folder.name).hex)
                        self.assertNotEqual(folder.name, trace_id)
                    return {"answer": "一个色块。", "model": "fixture"}

                with patch.dict("os.environ", STORY_DATA_DIR=str(root), STREAMFLEX_ALLOWED_MEDIA_ROOTS=str(root),
                                STORY_EVIDENCE_DSN="fixture", STORY_BUSINESS_DSN="fixture", STORY_RELATION_INDEX="",
                                ARK_API_KEY="fixture", STORY_ARK_BASE_URL=""), \
                        patch("app.dialogue.provider.dotenv_values", return_value={}), \
                        patch.object(dialogue, "manifest", return_value=version), \
                        patch.object(dialogue, "cards", return_value=[]), patch.object(dialogue, "run", side_effect=reply):
                    self.assertEqual(main.answer_current_film(request).reply, "一个色块。")

            results = sorted((root / "dialogue-answers" / sha).glob("*/viewer-result.json"))
            self.assertEqual(len(results), 2)
            for result in results:
                self.assertEqual(json.loads(result.read_text())["evidence_version"], "v1")
            self.assertEqual(list((root / "dialogue-live").iterdir()), [root / "dialogue-live" / trace_id])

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

    def test_empty_and_single_reference_lists_preserve_text_and_offsets(self):
        parts = [{"text":"他回答，","ref":[]}, {"text":"我来。","ref":["E84"]}]
        text, refs, links = read_answer({"answer_parts":parts})
        self.assertEqual(text, "他回答，我来。")
        self.assertEqual(refs, ["E84"])
        self.assertEqual(links, [{"phrase":"我来。","ref":"E84","offset":4}])
        for invalid in (["E1","E2"],[None],[1],[["E2"]],[""]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                read_answer({"answer_parts":[{"text":"我来。","ref":invalid}]})

    def test_two_lines_in_one_group_get_their_own_cards_in_prose_order(self):
        parts = [{"text":"等我一下","ref":"D1"},{"text":"，"},{"text":"后来呢","ref":"D7"},
                 {"text":"，"},{"text":"我们一起走","ref":"D1"}]
        answer, _, links = read_answer({"answer_parts":parts})
        ranges = [{"ref":"D1","start_ms":0,"end_ms":10000},{"ref":"D7","start_ms":12000,"end_ms":21000}]
        items = phrase_ranges(answer,links,ranges)
        self.assertEqual([i["title"] for i in items],["等我一下","后来呢","我们一起走"])
        cards = [{"id":f"C{n}","offset":item["offset"],"refs":[item["ref"]]} for n,item in enumerate(items,1)]
        self.assertEqual(bind_phrases(answer,links,cards),"[等我一下](#clip-C1)，[后来呢](#clip-C2)，[我们一起走](#clip-C3)")
        rows = [("字幕",500,1000,"等我"),("字幕",1000,1600,"一下"),("字幕",5000,7000,"我们一起走"),
                ("转写",5200,7400,"我们一起走")]
        self.assertEqual(dialogue_phrase_span("我们一起走",rows,(0,10000)),(5000,7400))
        self.assertEqual(dialogue_phrase_span("等我一下",rows,(0,10000)),(500,1600))
        self.assertEqual(dialogue_phrase_span("去看电影",rows,(0,10000)),(0,10000))
        rows.append(("字幕",8100,9000,"我们一起走"))
        self.assertEqual(dialogue_phrase_span("我们一起走",rows,(0,10000)),(0,10000))

    def test_explicit_evidence_prefix_recovers_only_a_known_direct_source(self):
        result = {"answer_parts":[{"text":"从E239的核验记录来看，全班喊他入列。"},
                                  {"text":"结合之前的E116等片段，可能与告别有关。"}]}
        text, refs, links = read_answer(result,direct_refs={"E239"})
        self.assertEqual(refs,["E239"])
        self.assertTrue(text.startswith("全班喊他入列。"))
        self.assertEqual(links,[{"ref":"E239","phrase":"全班喊他入列。","offset":0}])
        self.assertFalse(read_answer({"answer_parts":[{"text":"从E239的核验记录来看，E15也提到此事。"}]},
                                     direct_refs={"E239","E15"})[1])

    def test_long_quote_only_links_the_original_phrase_and_omits_the_gap(self):
        text = "同学们在拍摄集体照前已经站好队，这时发现还有人没来，于是有人问“还有个人呢”。目前没有直接证据解释完整动机。"
        body, refs, links = read_answer({"answer_parts":[{"text":text,"ref":"E1"}]})
        self.assertEqual(refs,["E1"])
        self.assertIn("发现还有人没来",body)
        self.assertNotIn("目前没有直接证据",body)
        self.assertEqual(links[0]["phrase"],"还有个人呢")
        self.assertFalse(matches_viewer_language("飞哥为什么过来？","They call '飞哥' so that he can join them."))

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
