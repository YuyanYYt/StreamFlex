import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from app.dialogue import fast
from app.dialogue.ingest import FINAL_MODEL, LITE
from app.dialogue.provider import ArkError
from app.dialogue.route import Row


def evidence(ident, kind, start, end, text, source):
    return Row(ident,kind,start,end,text,"",source,set())


class DialogueRouteTests(unittest.TestCase):
    def test_caption_gaps_and_reviews_keep_their_original_times(self):
        subtitle=evidence("subtitle-1","subtitle",1000,2000,"原字幕","字幕")
        rows=[evidence("asr-1","asr",1100,1900,"原字幕","转写"),
              evidence("asr-2","asr",1100,1900,"复听结果","疑难复听"),
              evidence("asr-3","asr",2500,3200,"字幕间隙","转写")]
        text, mapping, coverage=fast.collect_dialogue(Mock(by_kind={"subtitle":[subtitle],"asr":rows}))
        self.assertEqual(text.count("原字幕"),1)
        self.assertEqual([item["id"] for item in mapping["D001"]],["subtitle-1","asr-2","asr-3"])
        self.assertEqual(coverage["retained_utterances"],3)

    def test_complete_then_invalid_and_incomplete_answers(self):
        index=Mock(sha="version",by_kind={"subtitle":[evidence("s","subtitle",1,900,"学生问好","字幕")],"asr":[]})
        index.search.return_value=[]
        good={"status":"answer","basis":"dialogue","answer":"学生问好。","refs":["D001"]}
        bad={**good,"refs":["D777"]}
        for payload,expected in ((good,"full_dialogue"),(bad,"full_evidence_loop"),(None,"full_evidence_loop")):
            with self.subTest(expected=expected,payload=payload), TemporaryDirectory() as folder:
                api=Mock()
                if payload:
                    api.chat.return_value=dict(text=json.dumps(payload),request_id="unit",model=FINAL_MODEL)
                else:
                    api.chat.side_effect=ArkError(200,"Incomplete","truncated","unit")
                with patch.object(fast,"Index",return_value=index), patch.object(fast,"evidence_loop",return_value={}) as deep:
                    result=fast.run(None,Path(folder)/"source.mp4","发生什么？",FINAL_MODEL,folder,api,gate_model=LITE,pg_store=Mock())
                self.assertEqual(result["branch"],expected)
                self.assertFalse(api.chat.call_args.kwargs["low"])
                self.assertEqual(deep.called, expected=="full_evidence_loop")
                if expected=="full_dialogue":
                    self.assertEqual(result["citation_ranges"][0]["ref"],"D001")

    def test_history_does_not_trigger_visual_routing(self):
        index=Mock(sha="version",by_kind={"subtitle":[],"asr":[]})
        with TemporaryDirectory() as folder,patch.object(fast,"Index",return_value=index) as open_index,patch.object(fast,"evidence_loop",return_value={}) as deep:
            reply=fast.run(None,Path(folder)/"video","上次问画面中有什么？本轮他为什么离开？",FINAL_MODEL,folder,Mock(),
                           gate_model=LITE,pg_store=Mock(),latest_question="他为什么离开？")
            self.assertTrue(open_index.called)
            self.assertIn("缺少屏幕字幕",reply["fallback_reason"])
            self.assertEqual(deep.call_args.kwargs["anchor_question"],"他为什么离开？")

    def test_valid_dialogue_and_scene_refs_share_the_original_fast_path(self):
        index = Mock(sha="version", by_kind={"subtitle":[evidence("s","subtitle",1000,1800,"等我一下","字幕")],"asr":[]})
        scene = evidence("sc","scene",0,26000,"放学后两人告别","场景")
        index.search.return_value = [(scene, {"keyword":True,"vector":True,"weighted_terms":1,"cosine":0.83})]
        reply = {"status":"answer","basis":"dialogue","answer_parts":[{"text":"他让同学等等。","ref":"D001"},{"text":"当时已经放学了。","ref":"S01"}]}
        provider = Mock()
        provider.chat.return_value = {"text":json.dumps(reply),"request_id":"unit","model":FINAL_MODEL}
        with TemporaryDirectory() as folder, patch.object(fast,"Index",return_value=index):
            result = fast.run(None,None,"临走时说了什么？",FINAL_MODEL,folder,provider,gate_model=LITE,pg_store=Mock())
        self.assertEqual(result["branch"], "full_dialogue")
        self.assertEqual([r["ref"] for r in result["citation_ranges"]], ["D001","S01"])
        self.assertEqual(provider.chat.call_count, 1)

    def test_short_caption_overlap_preserves_subject_and_negation(self):
        index=Mock(by_kind={"subtitle":[evidence("s","subtitle",8000,8200,"谢谢","字幕")],
                            "asr":[evidence("a","asr",4000,8100,"我从未向对方道歉。谢谢。","转写")]})
        self.assertIn("我从未向对方道歉",fast.collect_dialogue(index)[0])

    def test_boundary_negation_triggers_review(self):
        from app.dialogue.alignment import differences, adjacent_pair
        for a,b in [("要伤害他","不要伤害他"),("我答应了没","我答应了")]:
            self.assertIn("否定",[item["category"] for item in differences(a,b)])
        aligned,_ = adjacent_pair({"start":1,"end":2,"text":"要走"},[{"start_ms":1000,"end_ms":2000,"text":"不要走"}])
        self.assertIsNotNone(aligned)
        self.assertTrue(differences(aligned["normalized_audio"], aligned["normalized_ocr"]))

    def test_visual_alternatives_require_observation(self):
        with TemporaryDirectory() as folder, patch.object(fast,"evidence_loop",return_value={}) as deep:
            fast.run(None,None,"老师的外套是红的还是蓝的？",FINAL_MODEL,folder,Mock(),gate_model=LITE,pg_store=Mock())
            self.assertTrue(deep.call_args.kwargs["require_visual"])
