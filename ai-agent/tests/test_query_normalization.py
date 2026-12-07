from types import SimpleNamespace
import unittest

from app.dialogue.relation_clues import adjacent_status_event, normalize_kinship_query


def film(*names):
    return SimpleNamespace(entities={name: SimpleNamespace(aliases=(name,), is_object=False) for name in names})


class QueryNormalizationTest(unittest.TestCase):
    def test_typo_and_optional_possessive_share_one_lookup(self):
        graph = film("顾林", "顾远")
        expected = "顾林的外公为什么离开？"
        for question in ("顾临外公为什么离开", "顾临的外公为什么离开？", "顾林的姥爷为什么离开?"):
            self.assertEqual(normalize_kinship_query(question, graph), expected)

    def test_exact_name_wins_over_homophone(self):
        graph = film("顾林", "顾临")
        self.assertEqual(normalize_kinship_query("顾临外公怎么了", graph), "顾临的外公怎么了？")

    def test_ambiguous_homophone_is_preserved(self):
        question = "顾临外公怎么了"
        self.assertEqual(normalize_kinship_query(question, film("顾林", "顾琳")), question)

    def test_unrelated_question_is_preserved(self):
        question = "顾临怎么受伤了？"
        self.assertEqual(normalize_kinship_query(question, film("顾林")), question)

    def test_status_event_needs_related_events_on_both_sides(self):
        before, target, after = [SimpleNamespace(id=i, start_ms=t, end_ms=t + 2500)
                                 for i, t in (("first", 0), ("middle", 2500), ("last", 5000))]
        reading = SimpleNamespace(id="reading", start_ms=3000, body="屏幕读数剩余 5%")
        index = SimpleNamespace(by_id={row.id: row for row in (before, target, after)},
                                overlapping=lambda kind, *_: [reading] if kind == "subtitle" else [])
        graph = SimpleNamespace(entity_events={"person": (before.id, after.id)},
                                adjacent={before.id: (target.id,), target.id: (before.id, after.id), after.id: (target.id,)})
        self.assertEqual(adjacent_status_event(index, graph, "person"), (target, reading))
        graph.entity_events["person"] = (before.id,)
        self.assertIsNone(adjacent_status_event(index, graph, "person"))
