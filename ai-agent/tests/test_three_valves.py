import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
import numpy as np

from app.dialogue.evidence_context import terms
from app.dialogue import fast
from app.dialogue.intent import QuestionIntent
from app.dialogue.provider import ArkError, Provider, answer_format
from app.dialogue.route import Row
from app.dialogue.story_relations import Entity, FilmRelations, MAX_IMPLICIT_BRIDGE_SHARE
from app.dialogue.three_valves import answer
from app.dialogue.valve_context import EVIDENCE_CHARACTERS, Evidence, assemble, numbered_narration
from app.dialogue.review_location import match_review_hint
from app.dialogue.timed_sources import group_captions
from app.dialogue.relation_clues import kinship_sources
from app.dialogue.valve_context import _scene_excerpt


def row(ident, text, start, kind="asr", duration=800):
    return Row(ident, kind, start, start + duration, text, "", "", terms(text))


class ThreeValvesTests(unittest.TestCase):
    def test_semantic_entry_and_explicit_names_have_separate_bridge_rules(self):
        aligned, prop_vector, unrelated = np.eye(3, 2048, dtype="<f4")
        events = [f"event:{i:02d}" for i in range(23)]
        hero_events = events[:14]
        prop_events = [events[0], events[12], events[20]]
        entity_events = {"hero": hero_events, "prop": prop_events}
        graph = FilmRelations(
            {"hero": Entity.from_counts(["光舟"], 23, 14, aligned.tobytes(), False),
             "prop": Entity.from_counts(["铜钥匙"], 23, 3, prop_vector.tobytes(), True)},
            {event: tuple(key for key, members in entity_events.items() if event in members) for event in events},
            entity_events, {}, {event: (aligned + unrelated) / math.sqrt(2) for event in events},
        )
        index = SimpleNamespace(by_id={ident: row(ident, "", i * 25000, "event") for i, ident in enumerate(events)},
                                idf={})

        def expand(question, vector):
            return {r.id for r in graph.expand(index, question, "", vector, {events[0]})}

        self.assertEqual(expand("后来呢", unrelated), set(prop_events[1:]))
        # The misspelled name can enter via cosine. Only ten direct events plus the rare prop's trail qualify.
        by_sound = expand("光州后来呢", aligned)
        self.assertEqual(len(by_sound & set(hero_events)), 10)
        self.assertIn(events[20], by_sound)
        # Naming the hero explicitly keeps the documented bridge override.
        self.assertEqual(expand("光舟后来呢", unrelated), (set(hero_events) | set(prop_events)) - {events[0]})

    def test_automatic_bridge_cutoff_matches_original_rule_at_every_integer_degree(self):
        for total in (1, 5, 20, 23, 146, 342):
            for degree in range(1, total + 1):
                self.assertEqual(degree / total <= MAX_IMPLICIT_BRIDGE_SHARE,
                                 math.log1p(total / degree) >= 1.35, (degree, total))

    def test_graph_expansion_keeps_baseline_originals(self):
        evidence = Evidence()
        base = [evidence.add(row(f"base:{i}", f"第 {i} 句完整原标题。", i * 16000),
                             "initial", keyword=True) for i in range(150)]
        graph = []
        for i in range(55):
            graph.append(evidence.add(row(f"scene:{i}", "重复的章节概述" * 200, i * 9000, "event"),
                                      "requested_scene"))
            graph.append(evidence.add(row(f"graph:{i}", f"跨场的原话 {i}。", i * 21000), "linked_dialogue"))
        index = SimpleNamespace(idf={})
        _, baseline = assemble(index, evidence, "为什么", base, [], limit=18500)
        material, submitted = assemble(index, evidence, "为什么", base, graph)
        self.assertTrue(set(baseline).issubset(submitted))
        self.assertIn("跨场的原话", material)
        self.assertNotIn("重复的章节概述", material)
        self.assertLessEqual(len(material), 22000)

    def test_numbered_narration_includes_middle_stages_and_next_line(self):
        rows = [row("opening", "这个方案分为五个阶段。", 12000)]
        for ordinal, n in enumerate("一二三四五", 1):
            rows.append(row(str(ordinal), f"第{n}阶段的说明。", 12000 + ordinal * 20000))
        rows.insert(3, row("continued", "第二阶段的后半句话。".replace("第二阶段", "这个阶段"), 53300))
        index = SimpleNamespace(duration=200000,
                                overlapping=lambda kind, start, end: [r for r in rows
                                    if r.kind == kind and start <= r.start_ms < end])
        evidence = Evidence()
        evidence.add(rows[0], "initial")
        stages, refs = numbered_narration(index, evidence)
        self.assertEqual(stages, 5)
        self.assertEqual([evidence.entries[ref].id for ref in refs],
                         ["opening", "1", "2", "continued", "3", "4", "5"])

    def test_scene_context_and_review_keep_every_delivered_source_line(self):
        evidence = Evidence(person_aliases=(("安青",),))
        base = [evidence.add(row(f"raw:{i}", f"钟声响过，第{i}次交接当班记录。" * 3, i*1000),
                             "initial", keyword=True) for i in range(420)]
        extra = [evidence.add(row(f"graph:{i}", f"这是第{i}条独立的演出记录。", i*1200),
                              "linked_dialogue") for i in range(90)]
        base.append(evidence.add(row("name", "安青", 330900), "initial", keyword=True))
        scenes = [row(f"scene:{i}", "众人正在交接记录。" * 12, i*24000, "scene", 27000) for i in range(17)]
        scenes[-3] = row("introduction", "在当班的人中，戴白帽的安青主动留下。", 336000, "scene", 27000)
        chapter = row("chapter", "0-35秒：开门检查。" + "第一段。" * 12 +
                      "36-67秒：停电后有人点起油灯。" + "第二段。" * 12 +
                      "68-110秒：交班人终于到达。" + "第三段。" * 12, 0, "chapter", 120000)
        base.extend(evidence.add(r, "initial", keyword=True) for r in [scenes[0], chapter])
        empty = SimpleNamespace(idf={}, by_kind={})
        index = SimpleNamespace(idf={}, by_kind={"scene":scenes, "chapter":[chapter]})
        old_page, old_refs = assemble(empty, evidence, "什么时候交接？", base, extra)
        self.assertTrue(set(old_refs) & set(extra))
        original = dict(zip(old_refs, old_page.splitlines(), strict=True))
        scene_page, submitted = assemble(index, evidence, "什么时候交接？", base, extra, user_times=[338000])
        reviewed = [evidence.add(row("checked-"+str(i), "油灯被点亮。" * 800, 336000, "observation"), "source_review")
                    for i in range(2)]
        checked_page, checked = assemble(index, evidence, "什么时候交接？", base, extra,
                                         user_times=[338000], observations=reviewed)
        for material, refs in ((scene_page,submitted), (checked_page,checked)):
            delivered = dict(zip(refs,material.splitlines(),strict=True))
            self.assertEqual({ref:delivered[ref] for ref in original}, original)
            self.assertLessEqual(len(material), EVIDENCE_CHARACTERS)
        self.assertTrue(set(reviewed) <= set(checked))
        self.assertIn("戴白帽的安青", scene_page)
        self.assertIn("停电后有人点起油灯", scene_page)

    def test_contiguous_display_keeps_constituents_and_changes_of_reading(self):
        evidence = Evidence()
        fragments = ["水温 20% TEMP: 20%.", "TEMP:20%.", "水温 20%", "水温 2.0%", "水温 20%"]
        refs = [evidence.add(row(f"film:ocr:{i}", body, 200*i, "subtitle",200), "initial", keyword=True)
                for i,body in enumerate(fragments)]
        separate = evidence.add(row("film:ocr:later", fragments[0], 5000,"subtitle",200),"initial",keyword=True)
        audio = evidence.add(row("asr:actual", fragments[0], 0,"asr",200),"initial",keyword=True)
        index=SimpleNamespace(idf={},by_kind={})
        material, submitted=assemble(index,evidence,"读数怎样变化？",refs+[separate,audio],[])
        self.assertEqual(set(submitted),{refs[0],refs[3],refs[4],separate,audio})
        self.assertIn("[0,600] subtitle", material)
        self.assertEqual([r["id"] for r in evidence.describe(refs[0])["sources"]],
                         [f"film:ocr:{i}" for i in range(3)])
        self.assertEqual(evidence.entries[refs[0]].end_ms,200)

    def test_wrong_scene_relocated_by_hint_but_a_supported_position_is_preserved(self):
        evidence = Evidence()
        beach = row("beach","河边散步",1000,"frame")
        hatch = row("hatch","机械师旋转绿色舱门的把手",50000,"scene",27000)
        ref = evidence.add(beach,"initial"); good=evidence.add(hatch,"initial")
        idx=SimpleNamespace(by_id={r.id:r for r in [beach,hatch]},idf={},edge_scenes=lambda scope:[],
                            overlapping=lambda kind,l,r:[],postings={w:[hatch.id] for w in hatch.words})
        for supplied in (ref,None,good):
            selected,_=match_review_hint(idx,evidence,supplied,"核对绿色舱门的把手","发生了什么？","whole")
            self.assertEqual(selected,good)
        self.assertEqual(match_review_hint(idx,evidence,None,"是否下雪","天气","whole")[0],None)

    def test_two_speakers_repeating_words_do_not_share_a_display_interval(self):
        caps={str(t):row(f"film:ocr:{t}","我来。",t,"subtitle",200) for t in (0,200)}
        idx=SimpleNamespace(overlapping=lambda kind,l,r:[row(f"speaker-{l}","我来。",l)])
        self.assertFalse(group_captions(caps,caps,idx)[1])
        caps["0"].body="PMP-002 SYSTEM SHUTDOWN"
        caps["200"].body="PMP-003 SYSTEM SHUTDOWN"
        self.assertFalse(group_captions(caps,caps,idx)[1])

    def test_scene_excerpt_uses_unasked_performer_and_preserves_uncertainty(self):
        scene=("1. 阿青走向水闸。" * 14 + "\n2. 操作员李岚接过手柄，说我来开启水闸。" +
               "\n3. 阿青退到入口等待。" * 9 +
               "\n存疑：另一句画外音未能识别是谁。")
        text=_scene_excerpt(scene,"阿青后来怎样？",[row("spoken","我来开启水闸",3000)],{},175)
        self.assertIn("操作员李岚",text)
        self.assertIn("存疑",text)

    def test_reciprocal_term_retrieves_evidence_without_aliasing_the_other_relative(self):
        people={"owner":SimpleNamespace(is_object=False,aliases=("阿岚",)),
                "first":SimpleNamespace(is_object=False,aliases=("周航","姥爷")),
                "second":SimpleNamespace(is_object=False,aliases=("蒋宁","姥爷"))}
        witness=row("relation","阿岚是您的外孙女？",1000)
        other=row("stranger","有人来找他外孙。",2000)
        graph=SimpleNamespace(entities=people,expand=Mock(return_value=[]))
        idx=SimpleNamespace(raw=[witness,other])
        _,hits,names,_=kinship_sources(idx,graph,"说到外公，阿岚的外公后来怎样？",[],set(),set())
        self.assertEqual(hits,[witness])
        self.assertEqual(set(names),{"周航","蒋宁","姥爷"})
        self.assertNotIn("外孙",graph.expand.call_args.args[1])

    def test_optional_recipient_does_not_remove_prose_or_trigger_another_call(self):
        evidence = Evidence(person_aliases=(("青禾",), ("白石",)))
        source = evidence.add(row("utterance", "接好了！", 10000), "initial")
        scene = row("scene", "青禾把钥匙抛了出去，说接好了。接东西的人在画面外。", 1000, "scene", 27000)
        index = SimpleNamespace(idf={}, sha="film", duration=40000, by_kind={"scene":[scene]})
        parts = [{"text":"青禾遇事很果断。", "ref":""},
                 {"text":"她把钥匙抛出去，喊了一声“接好了”。", "ref":source}]
        provider = Mock()
        provider.embed_query.return_value = [1.0]*2048
        provider.chat.return_value = {"text":json.dumps({"answer_parts":parts,
            "review":{"mode":"none","ref":"","hint":"","at_ms":-1}})}
        def retrieve_once(index, query, embed):
            embed(query)
            return [], 0.0, 0.0
        with TemporaryDirectory() as temp, patch("app.dialogue.three_valves.retrieve",side_effect=retrieve_once), \
                patch("app.dialogue.three_valves.prepare",return_value=(evidence,[source],[],[],0)), \
                patch("app.dialogue.three_valves.source_observation") as review:
            result = answer(index, Path(temp), provider, "glm-5.4", "doubao-seed-2.1-lite",
                            QuestionIntent(evidence="dialogue",scope="whole",attitude_change=False),
                            Mock(), "青禾是什么样的人？","青禾是什么样的人？","青禾是什么样的人？",Mock())
        self.assertEqual(result["answer"], "".join(p["text"] for p in parts))
        self.assertEqual(result["refs"], [source])
        review.assert_not_called()
        provider.chat.assert_called_once()
        schema = answer_format("valves_final")["json_schema"]["schema"]
        self.assertEqual(set(schema["properties"]["answer_parts"]["items"]["required"]), {"text","ref"})

    def test_timed_out_intent_uses_one_normal_generation_and_only_original_citations(self):
        evidence = Evidence()
        actual = evidence.add(row("line", "请等下一班。", 21000), "initial")
        scene = row("scene", "等候的人在站台边对话。", 18000, "scene", 27000)
        header = evidence.add(scene, "initial", keyword=True)
        index = SimpleNamespace(duration=60000, idf={}, sha="film", by_kind={"scene":[scene]})
        provider = Mock()
        provider.embed_query.return_value = [1.0]*2048
        provider.chat.return_value = {"text":json.dumps({
            "review":{"mode":"none","ref":"","hint":"","at_ms":-1},
            "answer_parts":[{"text":"对方站在站台边，", "ref":header},{"text":"他说要等下一班。","ref":actual}]})}

        def retrieve_once(index, query, embed):
            embed(query)
            return [], 0, 0

        with TemporaryDirectory() as temp, patch.object(fast,"Index",return_value=index), \
                patch.object(fast,"classify",side_effect=ArkError(0,"IntentTimeout","deadline")), \
                patch.object(fast,"evidence_loop") as gate, \
                patch("app.dialogue.three_valves.retrieve",side_effect=retrieve_once), \
                patch("app.dialogue.three_valves.prepare",return_value=(evidence,[actual,header],[],[],0)):
            result = fast.run(None,None,"这一句是什么意思？","glm-5.4",temp,provider,
                              gate_model="doubao-seed-2.1-lite",pg_store=Mock(),relations=Mock(),separate_judgment=True)
            delivery = json.loads((Path(temp)/"three-valves-delivery.json").read_text())
        gate.assert_not_called()
        provider.chat.assert_called_once()
        self.assertIsNone(delivery["intent"]["attitude_change"])
        self.assertEqual(delivery["intent"]["error"], "IntentTimeout")
        self.assertIn("问题意图待定",provider.chat.call_args.args[1])
        self.assertEqual(result["refs"], [actual])
        self.assertEqual(result["branch"], "three_valves")

    def test_live_trace_records_first_content_before_stream_completion(self):
        evidence = Evidence()
        ref = evidence.add(row("line", "请等下一班。", 21000), "initial")
        index = SimpleNamespace(duration=60000, idf={}, sha="film", by_kind={"scene":[]})
        intent = QuestionIntent(evidence="dialogue", scope="whole", attitude_change=False)
        content = json.dumps({"answer_parts":[{"text":"请等下一班。", "ref":ref}], "review":{"mode":"none"}})

        def retrieve_once(index, query, embed):
            embed(query)
            return [], 0.123, 0.0

        def trace():
            return json.loads((Path(temp) / "trace.json").read_text())

        def prepare(*args):
            base = trace()[-1]
            self.assertEqual(base["stage"], "three_valves_base_retrieved")
            self.assertEqual(base["embedding_seconds"], 0.123)
            return evidence, [ref], [], [], 0

        def event(delta, finish=None):
            payload = {"model":"glm-5.4", "choices":[{"delta":delta, "finish_reason":finish}]}
            return ("data: " + json.dumps(payload) + "\n\n").encode()

        def stream():
            yield event({"reasoning_content":"private", "content":""})
            self.assertEqual(trace()[-1]["stage"], "three_valves_synthesis_started")
            yield event({"content":content[:1]})
            first = trace()[-1]
            self.assertEqual(first["stage"], "three_valves_first_content")
            self.assertEqual(set(first), {"stage", "pass_number", "first_content_seconds", "at_seconds"})
            self.assertEqual(first["pass_number"], 1)
            self.assertGreaterEqual(first["first_content_seconds"], 0)
            yield event({"content":content[1:]}, "stop")
            yield b"data: [DONE]\n\n"

        def handle(request):
            return httpx.Response(200, content=stream())

        with TemporaryDirectory() as temp, httpx.Client(transport=httpx.MockTransport(handle)) as client, \
                patch.object(fast, "Index", return_value=index), \
                patch.object(fast, "classify", return_value=(intent, "req")), \
                patch("app.dialogue.three_valves.retrieve", side_effect=retrieve_once), \
                patch("app.dialogue.three_valves.prepare", side_effect=prepare):
            provider = Provider.__new__(Provider)
            provider.http, provider.lock = client, threading.Lock()
            provider.log_path = Path(temp) / "requests.jsonl"
            provider.embed_query = Mock(return_value=[1.0]*2048)
            fast.run(None, None, "他说了什么？", "glm-5.4", temp, provider,
                     gate_model="doubao-seed-2.1-lite", pg_store=Mock(), relations=Mock(), separate_judgment=True)
            steps = [ev["stage"] for ev in trace() if ev["stage"].startswith("three_valves_")]
            self.assertEqual(steps, ["three_valves_base_retrieved", "three_valves_retrieval",
                                     "three_valves_synthesis_started", "three_valves_first_content", "three_valves_final"])

    def test_dialogue_route_honors_a_request_to_review_original(self):
        evidence = Evidence()
        original = evidence.add(row("source", "有一段对话。", 60000), "initial")
        observation = row("checked", "人物把整只盒子递过去。", 54000, "observation", 12000)
        observation.source = "video:media"
        index = SimpleNamespace(duration=180000, meta={}, sha="film", idf={},
                                center=lambda referenced, hint, at: referenced.mid)
        provider = Mock()
        provider.embed_query.return_value = [1.0] * 2048
        replies = iter([
            {"text":json.dumps({"answer_parts":[], "review":{"mode":"video","ref":original,
                                                            "hint":"确认递物动作","at_ms":-1}})},
            {"text":json.dumps({"answer_parts":[{"text":"把整只盒子递过去。","ref":"E2"}],
                                "review":{"mode":"none","ref":"","hint":"","at_ms":-1}})},
        ])
        record = Mock()

        def synthesize(*args, on_first_content, **kwargs):
            on_first_content(0.5)
            on_first_content(0.8)  # same pass, retried transport
            return next(replies)

        provider.chat.side_effect = synthesize

        def retrieve_once(index, query, embed):
            embed(query)
            return [], 0.1, 0.1

        with TemporaryDirectory() as temp, \
                patch("app.dialogue.three_valves.retrieve", side_effect=retrieve_once), \
                patch("app.dialogue.three_valves.prepare", return_value=(evidence, [original], [], [], 0)), \
                patch("app.dialogue.three_valves.source_observation",
                      return_value=(observation, {"left":54000,"right":66000,"mode":"video"})) as review:
            result = answer(index, Path(temp), provider, "glm-5.4", "doubao-seed-2.1-lite",
                            QuestionIntent(evidence="dialogue",scope="whole",attitude_change=False),
                            Mock(), "怎么递的？","怎么递的？","怎么递的？",record)
        self.assertEqual([(call.args[0], call.kwargs["pass_number"]) for call in record.call_args_list
                          if "pass_number" in call.kwargs],
                         [("three_valves_synthesis_started", 1), ("three_valves_first_content", 1),
                          ("three_valves_synthesis_started", 2), ("three_valves_first_content", 2)])
        provider.embed_query.assert_called_once()
        review.assert_called_once()
        self.assertEqual(provider.chat.call_count, 2)
        self.assertEqual(result["branch"], "three_valves")
        self.assertEqual(result["citation_ranges"][0]["start_ms"], 54000)
        self.assertEqual(result["final_effort"], "medium")

    def test_attitude_explanation_delivers_the_grounded_action_in_the_same_call(self):
        evidence = Evidence()
        refs = [evidence.add(row(str(i), line, (i+1)*13000), "initial") for i, line in enumerate(
            ("这条路可以绕过去。", "我把图纸带来了。", "那就一起走。"))]
        index = SimpleNamespace(idf={}, sha="example",duration=60000)
        provider = Mock()
        provider.chat.return_value = {"text":json.dumps({
            "answer_parts":[{"text":"她听说还有另一条路。", "ref":refs[0]}],
            "conduct_parts":[{"text":"她自己也带来了图纸。", "ref":refs[1]}],
            "outcome_parts":[{"text":"于是两人结伴出发。", "ref":refs[2]}],
            "review":{"mode":"none","ref":"","hint":"","at_ms":-1}})}

        def retrieve_once(index, query, embed):
            embed(query)
            return [], 0, 0

        with TemporaryDirectory() as temp, patch("app.dialogue.three_valves.retrieve",side_effect=retrieve_once), \
                patch("app.dialogue.three_valves.prepare",return_value=(evidence,refs,[],[],0)):
            result = answer(index,Path(temp),provider,"glm-5.4","doubao-seed-2.1-lite",
                            QuestionIntent(evidence="dialogue",scope="whole",attitude_change=True),
                            Mock(),"她怎么改变的？","她怎么改变的？","她怎么改变的？",Mock())
        provider.chat.assert_called_once()
        self.assertTrue(provider.chat.call_args.kwargs["explain_change"])
        self.assertEqual(result["answer"],"她听说还有另一条路。\n\n她自己也带来了图纸。\n\n于是两人结伴出发。")
        self.assertEqual(result["refs"],refs)
        self.assertNotIn("conduct_parts",answer_format("valves_final")["json_schema"]["schema"]["properties"])
        self.assertIn("conduct_parts",answer_format("valves_final",explain_change=True)["json_schema"]["schema"]["required"])

    def test_failed_status_review_requires_handoff_for_visual_questions(self):
        evidence = Evidence()
        source = evidence.add(row("line", "面板显示电量。", 500), "initial")
        evidence.status_review = (source, 500)
        provider = Mock()

        def retrieve(index, query, embed):
            embed(query)
            return [], 0, 0

        with patch("app.dialogue.three_valves.retrieve", side_effect=retrieve), \
             patch("app.dialogue.three_valves.prepare", return_value=(evidence, [source], [], [], 0)), \
             patch("app.dialogue.three_valves.observe", return_value=[]):
            result = answer(SimpleNamespace(duration=6000), None, provider, "model", "review",
                            QuestionIntent(evidence="visual", scope="whole", attitude_change=False, subject_status=True),
                            Mock(), "面板显示什么？", "面板显示什么？", "面板显示什么？", Mock())
        self.assertIsNone(result)
        provider.chat.assert_not_called()

    def test_streaming_provider_sends_medium_and_receives_structured_reply(self):
        answer_json = json.dumps({"answer_parts":[{"text":"有一段对白。","ref":"E1"}],
                                  "review":{"mode":"none","ref":"","hint":"","at_ms":-1}}, ensure_ascii=False)

        def handle(request):
            payload = json.loads(request.content)
            self.assertTrue(payload["stream"])
            self.assertEqual(payload["reasoning_effort"], "medium")
            self.assertNotIn("max_completion_tokens", payload)
            events = [
                {"model":"glm-5-4-261123","choices":[{"delta":{"reasoning_content":"ignored"}}]},
                {"choices":[{"delta":{"content":answer_json}}]},
                {"choices":[{"delta":{},"finish_reason":"stop"}]},
                {"choices":[]},
                {"choices":None,"usage":{"prompt_tokens":100}},
            ]
            body = "\n\n".join(["data: " + json.dumps(item) for item in events] + ["data: [DONE]"])
            return httpx.Response(200, content=body.encode(), headers={"x-request-id":"receipt"})

        with TemporaryDirectory() as temp, httpx.Client(transport=httpx.MockTransport(handle)) as client:
            provider = Provider.__new__(Provider)
            provider.http = client
            provider.log_path = Path(temp) / "requests.jsonl"
            provider.lock = threading.Lock()
            reply = provider.chat("glm-5.4", "问题", stage="valves_final", synthesis_effort="medium")
        self.assertEqual(reply["text"], answer_json)
        self.assertEqual(reply["usage"]["prompt_tokens"], 100)
        self.assertEqual(reply["request_id"], "receipt")
        self.assertIsNotNone(reply["first_content_seconds"])


if __name__ == "__main__":
    unittest.main()

