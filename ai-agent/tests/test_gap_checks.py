import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from app.dialogue import route
from app.dialogue.evidence_context import normalized, terms
from app.dialogue.gap_checks import GapChecks
from app.dialogue.ingest import FINAL_MODEL, LITE


def row(key, kind, start, text):
    return route.Row(key, kind, start, start + 1100, text, "", kind, terms(text))


def finding(item, ref):
    return {"item": item, "status": "direct", "importance": "core", "refs": [ref]}


class GapCheckTests(unittest.TestCase):
    def setUp(self):
        self.entries = {
            "E1": row("one", "subtitle", 1000, "请到西门。"),
            "E2": row("two", "asr", 1100, "请到西门！"),
            "E3": row("three", "subtitle", 34000, "西门停用，改从北门进入。"),
            "E4": row("four", "chapter", 0, "有人换了入口。"),
        }
        self.finding = finding("入口已经改到北门", "E3")
        self.change = {"issue":"G1", "before":"打算从西门进", "after":self.finding["item"],
                       "ref":"E3", "quote":"改从北门进入"}
        self.originals = {r: normalized(x.body) for r,x in self.entries.items() if x.kind != "chapter"}

    def first(self, extra=None):
        checks = GapChecks()
        checked = checks.check({"issues":["从哪个入口进？","谁来接车？"], "issue":"G1"}, "到哪儿交接？",
                               self.entries, extra or {"E1":self.originals["E1"]}, [finding("打算从西门进", "E1")])
        self.assertEqual(checked["reason"], "first_check")
        self.assertIsNone(checked["source"])
        return checks

    def test_only_a_new_original_that_changes_a_core_finding_can_reopen_the_same_gap(self):
        for label, delta, claims in [
                ("success", {}, [self.finding]),
                ("unquoted", {"quote":"门卫发了通知"}, [self.finding]),
                ("hidden", {"ref":"E999"}, [self.finding]),
                ("summary", {"ref":"E4","quote":"换了入口"}, [finding("入口有变", "E4")]),
                ("wrong_issue", {"issue":"G2"}, [self.finding]),
                ("unchanged", {"before":"入口已经改到北门"}, [self.finding]),
                ("only_extra_support", {}, [finding("打算从西门进", "E3")]),
                ("incidental", {}, [{**self.finding, "importance":"context"}]),
                ("same_utterance", {"ref":"E2","quote":"到西门"}, [finding("有人再次指向西门", "E2")])]:
            with self.subTest(label=label):
                checks = self.first()
                decision = {"issue":"G1", "change":{**self.change, **delta}}
                event = checks.check(decision, "", self.entries, self.originals, claims)
                self.assertEqual(event["reason"], "changed_conclusion" if label=="success" else "no_new_decisive_evidence")
                if label=="success":
                    self.assertEqual(event["source"], "E3")
                    self.assertEqual(checks.check(decision, "", self.entries, self.originals, claims)["reason"],
                                     "no_new_decisive_evidence")

    def test_same_id_expanded_to_previously_unread_words_counts_as_new_evidence(self):
        checks = self.first({"E3":normalized("西门停用")})
        event = checks.check({"issue":"G1","change":self.change}, "", self.entries, self.originals, [self.finding])
        self.assertEqual(event["reason"], "changed_conclusion")

    def test_another_question_can_be_investigated_even_with_no_progress_on_the_first(self):
        checks = self.first()
        self.assertEqual(checks.check({"issue":"G99","issues":["另换个说法"]}, "", self.entries,
                                      self.originals, [])["reason"], "no_new_decisive_evidence")
        self.assertEqual(checks.check({"issue":"G2"}, "", self.entries, self.originals, [])["reason"], "first_check")
        self.assertEqual(checks.check({"issue":"G1"}, "", self.entries, self.originals, [])["reason"],
                         "no_new_decisive_evidence")

    def test_new_original_observation_can_reopen_the_same_gap_and_lead_to_a_different_scene(self):
        line = self.entries["E1"]
        later = row("receipt", "subtitle", 48000, "收件人已经在北门签了字。")
        index = Mock(sha="doc", duration=60000, meta={}, idf={}, by_kind={}, rows=[line,later])
        index.near.return_value = []
        index.center.return_value = line.mid
        index.source_links.return_value = {}
        index.related_evidence.return_value = []
        index.linked_dialogue.return_value = {}
        original = finding("他们原来约在西门", "E1")
        updated = finding("收件地点改到北门", "E2")
        signal = "通知牌上写着改在北门签收。"
        steps = [
            {"action":"search","gap_priority":"critical","issues":["交接地点怎样确定"],"issue":"G1",
             "queries":["去哪里交接"],"claims":[original]},
            {"action":"review","basis":"visual","gap_priority":"critical","targets":[
                {"ref":"E1","at_ms":line.mid,"hint":"看交接的通知牌","mode":"frames"}],"claims":[original]},
            {"action":"search","issue":"G1","gap_priority":"critical","change":{
                "issue":"G1","before":"原约在西门","after":updated["item"],"ref":"E2","quote":"改在北门签收"},
             "queries":["北门的签收结果"],"claims":[updated]},
            {"action":"answer","gap_priority":"none","claims":[finding("收件人已在北门签字", "E3")]},
        ]
        def reply(model, prompt, *, stage, **kwargs):
            if stage=="source_review":
                return {"text":signal}
            if stage=="gate":
                return {"text":json.dumps(steps.pop(0))}
            self.assertEqual(stage,"final")
            self.assertIn(signal,prompt)
            return {"text":json.dumps({"answer_parts":[{"text":"收件人已在北门签字。","ref":"E3","findings":["K3"]}]})}
        api, score = Mock(), {"vector":False, "keyword":True, "weighted_terms":1, "cosine":-1}
        api.chat.side_effect = reply
        with TemporaryDirectory() as folder, patch.object(route,"Index",return_value=index), patch.object(
                route,"retrieve",side_effect=[([(line,score)],0,0), ([(line,score)],0,0), ([(later,score)],0,0)]) as search, patch.object(
                route,"extract_media",return_value=({"images":["frame.jpg"]},[line.mid])):
            result = route.run(None,None,"他们在哪里完成交接？",FINAL_MODEL,folder,api,gate_model=LITE)
            gates = [s for s in json.loads((Path(folder)/"trace.json").read_text()) if s["stage"]=="gate"]
        self.assertEqual([g["action"] for g in gates], ["search","review","search","answer"])
        self.assertEqual(gates[2]["gap_check"]["source"], "E2")
        self.assertEqual(gates[2]["gap_check"]["reason"], "changed_conclusion")
        self.assertEqual(search.call_count, 3)
        self.assertEqual(result["verified_windows"], 1)
        self.assertIn("北门签字", result["answer"])

    def test_repeated_search_then_local_settles_or_runs_the_required_media_review(self):
        line = self.entries["E1"]
        side_detail = row("background", "subtitle", 39000, "值班表挂在墙上。")
        for basis, media_modes in (("dialogue", set()), ("visual", {"video"}), ("audio", {"audio"}),
                                   ("audiovisual", {"audio", "video"})):
            with self.subTest(basis=basis), TemporaryDirectory() as folder:
                directory = Path(folder)
                index = Mock(sha="doc", duration=65000, meta={"has_audio":"1"}, by_kind={}, idf={},
                             rows=[line,side_detail])
                index.near.return_value = []
                index.center.side_effect = lambda r, hint, at: r.mid if at is None else at
                index.source_links.return_value = {}
                index.related_evidence.return_value = []
                index.linked_dialogue.return_value = {}
                grounded = finding("他们约在西门见。", "E1")
                gate = [
                    {"action":"search", "basis":"dialogue", "issue":"G1", "issues":["两人约在哪里见面？"],
                     "queries":["两人在什么地方见面"], "gap_priority":"critical", "claims":[grounded]},
                    {"action":"local", "basis":basis, "issue":"G1", "gap":"再找一次约定的会面地点",
                     "gap_priority":"critical", "claims":[grounded], "targets":[
                         {"ref":"E1","at_ms":1500,"hint":"辨别这次会面的实际信号","mode":"video" if basis!="audio" else "audio"}]},
                ]
                if media_modes:
                    gate.append({"action":"answer", "gap_priority":"none","claims":[grounded]})
                def chat(model, prompt, *, stage, **kwargs):
                    if stage=="gate":
                        return {"text":json.dumps(gate.pop(0))}
                    if stage=="source_review":
                        return {"text":"对方在西门回应了。", "request_id":"observed"}
                    self.assertEqual(stage,"final")
                    return {"text":json.dumps({"answer_parts":[{"text":"他们约在西门见。","ref":"E1","findings":["K1"]}]})}
                api = Mock()
                api.chat.side_effect = chat
                score = {"keyword":True, "vector":False, "weighted_terms":1, "cosine":-1}
                with patch.object(route,"Index",return_value=index), patch.object(route,"retrieve",side_effect=[
                        ([(line,score)],0,0), ([(side_detail,score)],0,0)]) as search, patch.object(
                        route,"extract_media",side_effect=lambda media,dest,left,right,mode,frames: ({mode:"clip"}, [])):
                    result = route.run(None,None,"他们怎么碰面的？",FINAL_MODEL,directory,api,gate_model=LITE)
                events = json.loads((directory/"trace.json").read_text())
                judgments = [e for e in events if e["stage"]=="gate"]
                self.assertEqual(search.call_count, 2)
                self.assertFalse(gate)
                self.assertEqual(judgments[1]["gap_check"]["reason"], "no_new_decisive_evidence")
                self.assertEqual(judgments[1]["action"], "review" if media_modes else "partial")
                self.assertEqual({s["mode"] for s in events if s["stage"]=="source_review"}, media_modes)
                self.assertEqual(result["verified_windows"], len(media_modes))
                self.assertIn("约在西门", result["answer"])
