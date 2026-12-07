from collections import defaultdict
from types import SimpleNamespace
import unittest

from app.dialogue.evidence_context import (
    cached_read_target, evidence_line, merge_findings, pack_evidence, terms, unread_directory, unsupported_findings,
)
from app.dialogue.presentation import retain_verified_findings
from app.dialogue.route import Index, Row, review_targets
from app.dialogue.review_location import locate_review, scene_cues


def row(ref, kind, start, end, body, source=""):
    return Row(ref, kind, start, end, body, "", source, terms(body))


def claim(text, refs, *, key="K1", correction="", status="direct"):
    return {"key": key, "item": text, "refs": refs, "correction": correction, "status": status}


class EvidenceContextTests(unittest.TestCase):
    def test_mixed_script_names_and_screen_messages_survive_packing(self):
        for original in ("实验的代号是 Project Green Lantern", "屏幕显示 WATER LEVEL LOW",
                         "上岸之前别开门 Keep the door closed"):
            with self.subTest(body=original):
                source = row("S", "subtitle", 3000, 4100, original)
                line = evidence_line("E1", source, "屏幕上写了什么？", 700)
                self.assertIn(original, line)

    def test_keep_adjacent_originals_and_conflicting_transcription_in_time_order(self):
        evidence = {
            "E1": row("a", "subtitle", 1100, 2000, "轮机长替我们"),
            "E2": row("b", "asr", 1200, 1950, "轮机长替我们"),
            "E3": row("c", "subtitle", 2000, 3000, "把工具还给了对岸的船工"),
            "E4": row("d", "asr", 2200, 2950, "没把工具还给对岸的船工", "独立复听"),
            "E5": row("e", "subtitle", 3100, 4000, "另外补了三枚铆钉"),
            "E6": row("s", "chapter", 0, 90000, "章节中的转述"),
        }
        origins = {k: [{"phase": "hit_turn", "anchor": "E1"}] for k in evidence}
        text, refs = pack_evidence(evidence, origins, "工具由谁送还？", [], 1200, idf={})
        self.assertIn("把工具还给了对岸的船工", text)
        self.assertIn("没把工具还给对岸的船工", text)
        self.assertIn("另外补了三枚铆钉", text)
        self.assertEqual(text.count("轮机长替我们"), 1)
        self.assertLess(text.index("轮机长替我们"), text.index("另外补了三枚铆钉"))
        self.assertEqual(set(refs), {"E1", "E3", "E4", "E5", "E6"})
        self.assertLessEqual(len(text), 1200)

    def test_confirmed_originals_survive_even_when_bigger_than_the_normal_page(self):
        entries = {r: row(r, "asr", i*10000, i*10000+1000, "原始录音" * 4 + r)
                   for i, r in enumerate(("E1", "E2", "E3", "E4"))}
        claims = [claim("最初决定", ["E1", "E2", "E3"]), claim("后来的原因", ["E4"], key="K2")]
        text, refs = pack_evidence(entries, defaultdict(list, {r: [] for r in entries}),
                                   "她为什么动身？", claims, 98, idf={})
        self.assertIn("E1", refs)
        self.assertIn("E4", refs)
        self.assertEqual(set(refs), set(entries))
        self.assertGreater(len(text), 98)

    def test_all_retrieved_summary_types_keep_a_source_even_beyond_the_fourth_hit(self):
        entries, origins = {}, {}
        for i, kind in enumerate(["scene", "event", "chapter"] * 4):
            parent, child = f"H{i}", f"S{i}"
            at = 1000 + i * 25000
            entries[parent] = row(parent, kind, at, at + 20000, f"车站公告改在第{i}个登车口")
            entries[child] = row(child, "subtitle", at, at + 1000, f"请从第{i}个登车口进站")
            origins[parent] = [{"phase": "initial", "keyword": True}]
            origins[child] = [{"phase": "linked_dialogue", "anchor": parent}]
        _, refs = pack_evidence(entries, origins, "从哪个登车口出发", [], 500, idf={})
        self.assertEqual(set(refs), set(entries))

    def test_unread_spans_address_all_remaining_evidence_and_promote_the_requested_source(self):
        entries = {f"E{i}": row(f"s{i}", "subtitle", i*10000, i*10000+1800,
                                "去码头接应" if i==74 else f"第{i}站清点器材") for i in range(150)}
        origins = {r: [] for r in entries}
        _, seen = pack_evidence(entries, origins, "核对器材", [], 260, idf={})
        pages, directory = unread_directory(entries, set(seen), "准备出发", {}, 260)
        self.assertTrue(directory)
        self.assertEqual(set(entries) - set(seen), {ref for refs in pages.values() for ref in refs})
        key = next(k for k, refs in pages.items() if "E74" in refs)
        ref, center = cached_read_target(entries, pages[key], "码头接应", None, {})
        self.assertEqual((ref, center), ("E74", entries["E74"].mid))
        material, submitted = pack_evidence(entries, origins, "核对器材", [], 260, idf={}, requested=[ref])
        self.assertIn(ref, submitted)
        self.assertIn("去码头接应", material)
        self.assertNotIn(key, submitted)

    def test_distinct_findings_can_share_a_source_without_losing_an_omitted_reason(self):
        supplied = {"E1": row("a","asr",1500,3000,"我答应留下，是因为潮水还没退。")}
        response = {"answer_parts": [{"text": "她答应留下。", "ref": "E1", "findings": ["K1"]}]}
        claims = [claim("她答应留下", ["E1"]), claim("她当时留下是因为潮水还没退", ["E1"], key="K2")]
        text, _, links = retain_verified_findings(response, "她答应留下。", ["E1"], [], claims, supplied, "为什么？")
        self.assertIn("因为潮水还没退", text)
        self.assertEqual(links[0]["ref"], "E1")
        self.assertEqual(text[links[0]["offset"]:][:len(links[0]["phrase"])], links[0]["phrase"])

    def test_later_round_requires_new_relevant_original_to_reverse_a_finding(self):
        entries = {
            "E1": row("a", "subtitle", 1000, 2100, "车票已经交给领队了。"),
            "E2": row("b", "asr", 20000, 23000, "轮船今天提前离港。"),
            "E3": row("c", "subtitle", 60000, 62000, "刚刚说错了，车票还在我手里。"),
            "E4": row("d", "chapter", 0, 120000, "车票还在当事人手里。"),
        }
        known = merge_findings([], [claim("车票已交给领队", ["E1"])], entries)
        for data in [claim("她只打算交票", ["E2"]), claim("车票还在她手里", ["E1"], correction="上一句说错"),
                     claim("车票还在她手里", ["E2"], correction="后文纠正"),
                     claim("车票还在她手里", ["E4"], correction="章节称尚未交票"),
                     claim("是否交票未知", [], status="missing")]:
            with self.subTest(data=data):
                self.assertEqual(merge_findings(known, [data], entries), known)
        correction = claim("车票还在她手里", ["E3"], correction="本人更正说“车票还在我手里”。")
        revised = merge_findings(known, [correction], entries)
        self.assertEqual([(v["key"], v["item"], v["refs"]) for v in revised],
                         [("K1", "车票还在她手里", ["E3"])])

    def test_optional_background_does_not_force_another_judgment_when_core_is_grounded(self):
        entries = {"E1": row("s", "subtitle", 0, 1200, "桥断了，咱们乘船。"),
                   "E2": row("h", "chapter", 0, 120000, "附近发生过水灾。")}
        supported = {**claim("桥断了才要乘船", ["E1"]), "importance": "core"}
        background = {**claim("附近发生过水灾", ["E2"], key="K2"), "importance": "context"}
        self.assertEqual(unsupported_findings([supported, background], entries, "optional"), [])
        missing = {**claim("桥断了才要乘船", ["E2"]), "importance": "core"}
        self.assertEqual(unsupported_findings([missing], entries, "none"), [missing])

    def test_two_times_in_one_chapter_survive_target_order_and_duplicates(self):
        index = SimpleNamespace(duration=240000, meta={})
        entries = {"E1": row("chapter", "chapter", 100000, 220000, "雨中靠岸")}
        first = {"ref": "E1", "mode": "video", "at_ms": 118000}
        second = {"ref": "E1", "mode": "video", "at_ms": 158000}
        untimed = {"ref": "E1", "mode": "video"}
        for targets in ([first, second], [second, first], [untimed, first], [first, untimed], [untimed, untimed],
                        [{**untimed, "at_ms": 38000}, first], [{**untimed, "at_ms": True}, first]):
            with self.subTest(targets=targets):
                located = review_targets(index, entries, targets, user_times=[118000, 158000])
                self.assertEqual({(v["left"], v["right"]) for v in located},
                                 {(112000, 124000), (152000, 164000)})
        same = review_targets(index, entries, [first, first], user_times=[118000])
        self.assertEqual(len(same), 1)

    def test_scene_cues_and_review_can_cross_a_chapter_boundary(self):
        anchor = row("chapter", "chapter", 120000, 240000, "章节")
        first = row("sc1", "scene", 96000, 123000,
                    "1. 20-23秒：信使把钥匙递出。\n2. 23-26秒：钥匙脱手落向水面。")
        following = row("sc2", "scene", 120000, 147000, "1. 0-4秒：钥匙落水激起水花。")
        frames = [row(str(t), "frame", t, t+1, "") for t in range(114000, 144000, 2000)]
        rows = [first, following, *frames]
        def overlap(kind, start, end):
            return [r for r in rows if r.kind == kind and r.start_ms < end and r.end_ms > start]
        index = SimpleNamespace(duration=250000, meta={}, idf={}, overlapping=overlap)
        raw_hint = "核对钥匙从脱手到落水的连续画面"
        self.assertIn((122000, "1. 0-4秒：钥匙落水激起水花。"), list(scene_cues(following)))
        center = locate_review(index, anchor, raw_hint, "video", frame_scenes=[first], question="钥匙是怎么掉的")
        self.assertIsNotNone(center)
        self.assertTrue(center-6000 <= 118000 and center+6000 > 122000)
        self.assertIsNone(locate_review(index, anchor, "直升机旋翼", "video"))

    def test_overlapping_full_statement_is_retained_without_a_source_link(self):
        chapter = row("lead", "chapter", 20000, 40000, "值班记录：“开闸前先等水位齐平。”")
        statement = row("s", "asr", 18300, 21200, "开闸前先等水位齐平。")
        unrelated = row("c", "subtitle", 22000, 24000, "他已经累了。")
        index = Index.__new__(Index)
        index.idf = {}
        index.overlapping = lambda kind, start, end: [r for r in (statement, unrelated)
                                                      if r.kind==kind and r.start_ms < end and r.end_ms > start]
        self.assertIn(statement, index.linked_dialogue([chapter], "为何没开闸？", links={})["lead"])
