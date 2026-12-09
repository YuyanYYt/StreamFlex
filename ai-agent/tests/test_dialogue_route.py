import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from app.dialogue import fast, route
from app.dialogue.intent import QuestionIntent
from app.dialogue.ingest import FINAL_MODEL, LITE
from app.dialogue.provider import ArkError, Provider
from app.dialogue.route import Row


def evidence(ident, kind, start, end, text, source):
    return Row(ident,kind,start,end,text,"",source,set())


class DialogueRouteTests(unittest.TestCase):
    def test_unknown_offset_uses_evidence_midpoint_and_zero_remains_valid(self):
        window = evidence("opening", "scene", 0, 10000, "", "")
        index = route.Index.__new__(route.Index)
        index.duration, index.raw = 30000, []
        self.assertEqual(index.center(window, "", -1), window.mid)
        self.assertEqual(index.center(window, "", 0), 0)


    def test_unusable_read_target_uses_a_new_query_or_finishes_without_an_empty_judgment(self):
        line = evidence("s1", "subtitle", 2000, 3000, "修表铺周四开门", "字幕")
        detail = evidence("s2", "subtitle", 5000, 6500, "值班人已经签过字", "字幕")
        score = {"vector":False, "keyword":True, "weighted_terms":1, "cosine":-1}
        question = "修表铺的值班安排是什么？"
        next_query = "谁在表上签了字？"
        for queries, gap, needs_search in (([next_query], "还需查签字情况", True), ([question], "", False)):
            with self.subTest(queries=queries), TemporaryDirectory() as folder:
                index = Mock(sha="archive", duration=10000, rows=[line, detail], idf={}, meta={}, by_kind={})
                index.source_links.return_value = {}
                index.related_evidence.return_value = []
                index.linked_dialogue.return_value = {}
                index.near.return_value = []
                ready = {"item":"修表铺周四开门", "status":"direct", "importance":"core", "refs":["E1"]}
                calls = [{"action":"local", "claims":[ready], "gap_priority":"critical", "gap":gap,
                          "queries":queries, "targets":[{"ref":"P999999", "hint":"签字人"}]}]
                if needs_search:
                    calls.append({"action":"answer", "gap_priority":"none", "claims":[ready]})
                calls.append({"answer_parts":[{"text":"修表铺周四开门。","ref":"E1","findings":["K1"]}]})
                provider = Mock()
                provider.chat.side_effect = [{"text":json.dumps(reply)} for reply in calls]
                with patch.object(route, "Index", return_value=index), patch.object(
                        route, "retrieve", side_effect=[([(line,score)],0,0), ([(detail,score)],0,0)]) as retrieve:
                    result = route.run(None,None,question,FINAL_MODEL,folder,provider,gate_model=LITE)
                self.assertEqual([c.args[1] for c in retrieve.call_args_list], [question, next_query] if needs_search else [question])
                self.assertEqual([c.kwargs["stage"] for c in provider.chat.call_args_list],
                                 ["gate","gate","final"] if needs_search else ["gate","final"])
                self.assertIn("周四开门", result["answer"])

    def test_ready_reply_expands_only_when_the_unresolved_fact_needs_new_evidence(self):
        line = evidence("line","subtitle",1000,2500,"资料已由馆员交还","字幕")
        summary = evidence("summary","chapter",0,120000,"交接单曾经更正","概要")
        extra = evidence("extra","asr",71000,74000,"签收人后来亲自更正了交接单","原声")
        for secondary, priority, expected in (("context", "optional", 1), ("core", "critical", 2)):
            with self.subTest(secondary=secondary), TemporaryDirectory() as folder:
                index = Mock(sha="v",duration=160000,meta={},idf={},by_kind={}, rows=[line,summary,extra])
                index.source_links.return_value = {}
                index.linked_dialogue.return_value = {}
                index.related_evidence.return_value = []
                index.center.return_value = extra.mid
                index.near.side_effect = lambda center,radius=6000: [extra] if radius==8000 else []
                seq = [
                    {"action":"answer","gap_priority":priority,"claims":[
                        {"item":"资料已经归还", "status":"direct", "importance":"core", "refs":["E1"]},
                        {"item":"签收人更正了交接单", "status":"direct", "importance":secondary, "refs":["E2"]}]}
                ]
                if expected == 2:
                    seq.append({"action":"answer","gap_priority":"none","claims":[
                        {"item":"签收人更正了交接单","status":"direct","importance":"core","refs":["E3"]}]})
                seq.append({"answer_parts":[{"text":"资料已经归还。","ref":"E1","findings":["K1"]}]})
                provider = Mock()
                provider.chat.side_effect = [{"text":json.dumps(x)} for x in seq]
                scores = {"keyword":True,"vector":False,"weighted_terms":1,"cosine":-1}
                with patch.object(route,"Index",return_value=index), patch.object(
                        route,"retrieve",return_value=([(line,scores),(summary,scores)],0,0)):
                    route.run(None,None,"资料后来怎样了？",FINAL_MODEL,folder,provider,gate_model=LITE)
                calls=[call.kwargs["stage"] for call in provider.chat.call_args_list]
                self.assertEqual(calls, ["gate"] * expected + ["final"])
                final=json.loads((Path(folder)/"trace.json").read_text())[-1]
                self.assertEqual(any(c["item"]=="签收人更正了交接单" for c in final["claims"]), expected==2)

    def test_gap_can_read_a_cached_overflow_page_without_another_search(self):
        chapter = evidence("archive", "chapter", 0, 4000000, "渡船服务登记簿", "章节")
        rows = [evidence(f"r{i}", "subtitle", i*10000, i*10000+1200,
                         f"tag{i:04d} " + "例行清点码头物资，登记交接时间。" * 6, "字幕")
                for i in range(320)]
        for row in rows:
            row.words = route.terms(row.body)
        index = Mock(sha="archive", duration=4000000, rows=[chapter, *rows], idf={}, meta={}, by_kind={})
        index.source_links.return_value = {}
        index.related_evidence.return_value = rows
        index.linked_dialogue.return_value = {}
        index.near.side_effect = lambda center, radius=6000: [r for r in rows if abs(r.mid-center) < radius]
        score = {"vector": False, "keyword": True, "weighted_terms": 1, "cosine": -1}
        opened = {}
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            def reply(model, prompt, *, stage, **kwargs):
                if stage == "gate" and not opened:
                    page = json.loads((directory/"judge-1-delivery.json").read_text())
                    key, refs = next((k, v) for k, v in page["unread"].items() if v)
                    ref = refs[-1]
                    cached = json.loads((directory/"evidence-cache.json").read_text())[ref]
                    self.assertNotIn(ref, page["submitted"])
                    self.assertIn(key, prompt)
                    opened.update(ref=ref, key=key, body=cached["body"], first=set(page["submitted"]))
                    value = {"action": "local", "gap_priority": "critical",
                             "issues":["核对本班交接的记录","核对另一班的签收记录"], "issue":"G1", "targets": [
                        {"ref": key, "hint": cached["body"].split()[0], "at_ms": cached["start_ms"]}],
                        "claims": [{"item":"目录不能证明内容", "status":"direct", "refs":[key]}]}
                elif stage == "gate" and "folded" not in opened:
                    page = json.loads((directory/"judge-2-delivery.json").read_text())
                    self.assertIn(opened["ref"], page["submitted"])
                    self.assertIn(opened["body"], page["material"])
                    moved = opened["first"].difference(page["submitted"])
                    self.assertTrue(moved)
                    current_locations = {r: key for key, refs in page["unread"].items() for r in refs}
                    self.assertTrue(moved.issubset(current_locations))
                    ref = min(moved)
                    cached = json.loads((directory/"evidence-cache.json").read_text())[ref]
                    opened["folded"] = ref
                    value = {"action":"local", "gap_priority":"critical", "issue":"G2", "targets":[
                        {"ref":current_locations[ref],"at_ms":cached["start_ms"],"hint":cached["body"].split()[0]}]}
                elif stage == "gate":
                    page = json.loads((directory/"judge-3-delivery.json").read_text())
                    self.assertIn(opened["folded"], page["submitted"])
                    value = {"action":"answer", "gap_priority":"none", "claims":[
                        {"item":"交接时间已登记", "status":"direct", "importance":"core", "refs":[opened["folded"]]}]}
                else:
                    self.assertEqual(stage, "final")
                    value = {"answer_parts":[{"text":"交接时间已登记。", "ref":opened["folded"],"findings":["K2"]}]}
                return {"text": json.dumps(value)}
            provider = Mock()
            provider.chat.side_effect = reply
            with patch.object(route, "Index", return_value=index), patch.object(
                    route, "retrieve", return_value=([(chapter,score)], 0, 0)) as retrieve:
                result = route.run(None, None, "渡口的记录怎么说？", FINAL_MODEL, folder, provider, gate_model=LITE)
            self.assertEqual(retrieve.call_count, 1)
            self.assertEqual([c.kwargs["stage"] for c in provider.chat.call_args_list], ["gate","gate","gate","final"])
            self.assertEqual([c["ref"] for c in result["citation_ranges"]], [opened["folded"]])

    def dialogue_intent(self, evidence="dialogue", scope="whole"):
        intent = QuestionIntent(evidence=evidence, scope=scope, attitude_change=False)
        return self.enterContext(patch.object(fast, "classify", return_value=(intent, "intent-request")))

    def test_fast_answer_keeps_selected_direct_evidence_omitted_from_prose(self):
        findings = {"key_findings":[
            {"point":"她提前给队友留了一张车票","ref":"D002"},
            {"point":"她临时改了目的地","ref":"D099"},
            {"point":"她起初想独自出门","ref":"S01"},
        ]}
        eligible = fast.usable_findings(findings,{"D001":[],"D002":[],"S01":[]},"她为什么等队友？")
        self.assertEqual(
            fast.keep_key_findings("两人最后一起出发。",["D001"],eligible),
            ("两人最后一起出发。她提前给队友留了一张车票。",["D001","D002"]),
        )

    def test_final_calls_request_json_with_high_effort_and_unlimited_output(self):
        provider = Provider.__new__(Provider)
        response = {"model":FINAL_MODEL,"choices":[{"message":{"content":"{}"},"finish_reason":"stop"}]}
        for stage in ("fast_final","final","source_review"):
            with self.subTest(stage=stage), patch.object(provider,"_send",return_value=(response,"id",1)) as send:
                provider.chat(FINAL_MODEL,"JSON",stage=stage)
                payload = send.call_args.args[1]
                if stage == "source_review":
                    self.assertNotIn("reasoning_effort",payload)
                    self.assertNotIn("response_format",payload)
                else:
                    self.assertEqual(payload["reasoning_effort"],"high")
                    wire = payload["response_format"]
                    self.assertEqual(wire["type"],"json_schema")
                    self.assertTrue(wire["json_schema"]["strict"])
                    required = wire["json_schema"]["schema"]["required"]
                    self.assertIn("answer_parts",required)
                    self.assertEqual("status" in required,stage=="fast_final")
                    self.assertNotIn("max_tokens",payload)
                    self.assertNotIn("max_completion_tokens",payload)
        unsupported = ArkError(400,"InvalidParameter","response_format is not supported")
        with patch.object(provider,"_send",side_effect=[unsupported,(response,"id",1)]) as send:
            self.assertEqual(provider.chat(FINAL_MODEL,"JSON",stage="final")["text"],"{}")
            self.assertNotIn("response_format",send.call_args.args[1])
        with patch.object(provider,"_send",side_effect=ArkError(429,"Limit","later")) as send:
            with self.assertRaises(ArkError):
                provider.chat(FINAL_MODEL,"JSON",stage="final")
            send.assert_called_once()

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
        self.dialogue_intent()
        index=Mock(sha="version",by_kind={"subtitle":[evidence("s","subtitle",1,900,"学生问好","字幕")],"asr":[]})
        index.search.return_value=[]
        good={"status":"answer","basis":"dialogue","answer":"学生问好。","refs":["D001"]}
        bad={**good,"refs":["D777"]}
        listed = {"status":"answer","basis":"dialogue","answer_parts":[{"text":"学生问好。","ref":["D001"]}]}
        missing = {**listed, "answer_parts":[{"text":"学生问好。","ref":["D777"]}]}
        for payload,expected in ((good,"full_dialogue"),(listed,"full_dialogue"),(bad,"full_evidence_loop"),
                                 (missing,"full_evidence_loop"),([listed],"full_evidence_loop"),(None,"full_evidence_loop")):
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
                if isinstance(payload, list):
                    self.assertIn("顶层数组",result["fallback_reason"])
                if expected=="full_dialogue":
                    self.assertEqual(result["citation_ranges"][0]["ref"],"D001")

    def test_history_does_not_trigger_visual_routing(self):
        classify = self.dialogue_intent()
        index=Mock(sha="version",by_kind={"subtitle":[],"asr":[]})
        with TemporaryDirectory() as folder,patch.object(fast,"Index",return_value=index) as open_index,patch.object(fast,"evidence_loop",return_value={}) as deep:
            reply=fast.run(None,Path(folder)/"video","上次问画面中有什么？本轮他为什么离开？",FINAL_MODEL,folder,Mock(),
                           gate_model=LITE,pg_store=Mock(),latest_question="他为什么离开？")
            self.assertEqual(classify.call_args.args[2], "他为什么离开？")
            self.assertTrue(open_index.called)
            self.assertIn("缺少屏幕字幕",reply["fallback_reason"])
            self.assertEqual(deep.call_args.kwargs["anchor_question"],"他为什么离开？")

    def test_ending_question_does_not_accept_a_citation_only_to_earlier_background(self):
        self.dialogue_intent(scope="ending")
        line = evidence("s","subtitle",1000,1800,"昨天已经约好。","字幕")
        ending = evidence("last","scene",25000,37000,"两人在楼下汇合","场景")
        index = Mock(sha="version",by_kind={"subtitle":[line],"asr":[]})
        index.search.return_value = []
        index.edge_scenes.return_value = [ending]
        index.linked_dialogue.return_value = {}
        provider = Mock()
        provider.chat.return_value = {"text":'{"status":"answer","basis":"dialogue","answer":"两人事先约好了。","refs":["D001"]}',
                                      "request_id":"fixed","model":FINAL_MODEL}
        with TemporaryDirectory() as folder, patch.object(fast,"Index",return_value=index), \
                patch.object(fast,"evidence_loop",return_value={}):
            result = fast.run(None,None,"结尾他们为什么一起走？",FINAL_MODEL,folder,provider,gate_model=LITE,pg_store=Mock())
        self.assertEqual(result["branch"],"full_evidence_loop")
        self.assertIn("指定场景",result["fallback_reason"])

    def test_partial_answer_preserves_grounded_inference_without_the_gap(self):
        row = evidence("speech","subtitle",1000,2000,"等等小陈，咱们一起走。","字幕")
        index = Mock(sha="v", duration=20000, rows=[row], near=Mock(return_value=[]),
                     source_links=Mock(return_value={}), related_evidence=Mock(return_value=[]), linked_dialogue=Mock(return_value={}))
        scores = {"vector":True,"keyword":False,"cosine":0.8,"weighted_terms":0}
        provider = Mock()
        judgment = {"action":"partial","gap":"内部缺口信息",
                    "claims":[{"item":"他们等小陈一起走","status":"direct","refs":["E1"]},
                              {"item":"大家想同行","status":"inferred","refs":["E1"]},
                              {"item":"前往地点尚待查证","status":"missing","refs":[]}]}
        provider.chat.side_effect = [
            {"text":json.dumps(judgment),"model":LITE},
            {"text":'{"answer_parts":[]}',"model":FINAL_MODEL},
        ]
        with TemporaryDirectory() as folder, patch.object(route,"Index",return_value=index), \
                patch.object(route,"retrieve",return_value=([(row,scores)],0,0)) as retrieve:
            result = route.run(None,None,"旧的对话\n本轮观众问题：他们为什么停下来？",FINAL_MODEL,folder,provider,
                               gate_model=LITE,anchor_question="他们为什么停下来？")
        self.assertEqual(retrieve.call_args.args[1],"他们为什么停下来？")
        self.assertEqual(result["answer"],"他们等小陈一起走。从这些情节来看，大家想同行。")
        self.assertEqual([x["ref"] for x in result["citation_ranges"]],["E1"])
        prompt = provider.chat.call_args.args[1]
        self.assertNotIn("内部缺口信息",prompt)
        self.assertNotIn("前往地点尚待查证",prompt)

    def test_valid_dialogue_and_scene_refs_share_the_original_fast_path(self):
        self.dialogue_intent()
        index = Mock(sha="version", by_kind={"subtitle":[evidence("s","subtitle",1000,1800,"等我一下","字幕")],"asr":[]})
        scene = evidence("sc","scene",0,26000,"放学后两人告别","场景")
        index.search.return_value = [(scene, {"keyword":True,"vector":True,"weighted_terms":1,"cosine":0.83})]
        index.linked_dialogue.return_value = {"sc":index.by_kind["subtitle"]}
        reply = {"status":"answer","basis":"dialogue","answer_parts":[{"text":"他让同学等等。","ref":"D001"},{"text":"当时已经放学了。","ref":"S01"}]}
        provider = Mock()
        provider.chat.return_value = {"text":json.dumps(reply),"request_id":"unit","model":FINAL_MODEL}
        with TemporaryDirectory() as folder, patch.object(fast,"Index",return_value=index):
            result = fast.run(None,None,"临走时说了什么？",FINAL_MODEL,folder,provider,gate_model=LITE,pg_store=Mock())
            prompt = (Path(folder) / "model-input.txt").read_text()
            self.assertIn("同期原文：D001 00:01 等我一下",prompt)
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
        self.dialogue_intent("visual")
        with TemporaryDirectory() as folder, patch.object(fast,"evidence_loop",return_value={}) as deep:
            fast.run(None,None,"老师的外套是红的还是蓝的？",FINAL_MODEL,folder,Mock(),gate_model=LITE,pg_store=Mock())
            self.assertTrue(deep.call_args.kwargs["require_visual"])

    def test_incomplete_intent_defers_to_evidence_gate_once(self):
        provider = Mock()
        provider.chat.return_value = {"text":"{}", "request_id":"unit"}
        with TemporaryDirectory() as folder, patch.object(fast, "evidence_loop", return_value={}) as deep, \
                patch.object(fast, "Index") as fast_index:
            reply = fast.run(None, None, "他指的是谁？", FINAL_MODEL, folder, provider,
                             gate_model=LITE, pg_store=Mock())
        provider.chat.assert_called_once()
        fast_index.assert_not_called()
        deep.assert_called_once()
        self.assertEqual(reply["branch"], "full_evidence_loop")

    def test_located_material_gap_runs_media_node_then_judges_again(self):
        row = evidence("s", "subtitle", 1000, 2000, "大家一起走", "字幕")
        index = Mock(sha="v", duration=20000, rows=[row], meta={"has_audio":"1"}, by_kind={"frame":[]})
        index.near.return_value = []
        index.source_links.return_value = {}
        index.related_evidence.return_value = []
        index.linked_dialogue.return_value = {}
        index.center.return_value = 1500
        score = {"vector":True, "keyword":False, "cosine":0.8, "weighted_terms":0}
        partial = {"action":"partial", "basis":"dialogue", "gap_priority":"critical",
                   "claims":[], "targets":[{"ref":"E1", "hint":"确认招手的人", "mode":"frames"}]}
        done = {"action":"answer", "claims":[{"item":"她在招手。", "status":"direct", "refs":["E2"]}]}
        provider = Mock()
        provider.chat.side_effect = [{"text": json.dumps(partial)},
                                     {"text":"她在招手。","request_id":"observed"},
                                     {"text": json.dumps(done)},
                                     {"text":'{"answer_parts":[{"text":"她在招手。","ref":"E2"}]}'}]
        with TemporaryDirectory() as folder, patch.object(route, "Index", return_value=index), \
                patch.object(route, "retrieve", return_value=([(row,score)],0,0)), \
                patch.object(route, "extract_media", return_value=({"images":["frame.jpg"]},[1500])):
            result = route.run(None, None, "他们怎么打的招呼？", FINAL_MODEL, folder, provider, gate_model=LITE)
        self.assertEqual([call.kwargs["stage"] for call in provider.chat.call_args_list],
                         ["gate", "source_review", "gate", "final"])
        self.assertEqual(result["verified_windows"], 1)
        self.assertEqual(result["citation_ranges"][0]["ref"], "E2")

    def test_playback_dialogue_uses_doubao_judgment_and_glm_high_synthesis(self):
        row = evidence("line", "subtitle", 1000, 2000, "等等小陈，咱们一起走。", "字幕")
        index = Mock(sha="v", duration=20000, rows=[row], near=Mock(return_value=[]),
                     source_links=Mock(return_value={}), related_evidence=Mock(return_value=[]), linked_dialogue=Mock(return_value={}))
        scores = {"vector": True, "keyword": False, "cosine": 0.8, "weighted_terms": 0}
        judgment = {"action": "partial", "gap": "", "claims": [
            {"item": "他们等小陈一起走", "status": "direct", "refs": ["E1"]}]}
        requests = []
        def respond(endpoint, payload, stage):
            requests.append((stage, payload["model"], payload.get("reasoning_effort")))
            content = judgment if stage == "gate" else {"answer_parts": []}
            reply = {"model": payload["model"], "choices": [
                {"message": {"content": json.dumps(content)}, "finish_reason": "stop"}]}
            return reply, "receipt", 0
        self.dialogue_intent()
        provider = Provider.__new__(Provider)
        with TemporaryDirectory() as folder, patch.object(provider, "_send", side_effect=respond), \
                patch.object(route, "Index", return_value=index), \
                patch.object(route, "retrieve", return_value=([(row, scores)], 0, 0)):
            result = fast.run(None, None, "他们为什么停下？", "glm-5.4", folder, provider,
                              gate_model=LITE, pg_store=Mock(), separate_judgment=True)
        self.assertEqual(requests, [("gate", LITE, "low"), ("final", "glm-5.4", "high")])
        self.assertEqual(result["branch"], "full_evidence_loop")
        self.assertEqual(result["final_effort"], "high")

    def test_text_comparisons_omit_both_thinking_parameters(self):
        provider = Provider.__new__(Provider)
        for model in ("kimi-k3.1-pro", "glm-5.4"):
            reply = {"model":model, "choices":[{"message":{"content":"{}"},"finish_reason":"stop"}]}
            for stage in ("gate","gate_format_retry","fast_final","final"):
                with self.subTest(model=model,stage=stage), patch.object(provider, "_send", return_value=(reply,"id",0)) as send:
                    provider.chat(model, "test", stage=stage)
                    payload = send.call_args.args[1]
                    self.assertNotIn("reasoning_effort", payload)
                    self.assertNotIn("thinking", payload)
                    self.assertNotIn("max_tokens", payload)
