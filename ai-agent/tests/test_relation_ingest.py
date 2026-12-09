import json
from math import log
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import numpy as np

from app.dialogue.provider import ArkError
from app.dialogue.relation_ingest import RelationRows, assemble_relations, event_observation, prepare_entity_layer
from app.dialogue.relation_store import pg_relations, write_relations
from app.dialogue.story_relations import entity_idf


class RelationIngestTests(unittest.TestCase):
    def test_merge_observed_aliases_and_resume_without_new_model_requests(self):
        events = (("event:0", 0, 27000, "玛拉从箱子取出钥匙", None),
                  ("event:24000", 24000, 51000, "队员玛拉把钥匙放回箱子", None),
                  ("event:48000", 48000, 51000, "另一人进入", None))
        observed = {"event:0": [("person", "玛拉", "取钥匙"), ("object", "钥匙", "取出")],
                    "event:24000": [("person", "队员玛拉", "归还"), ("object", "钥匙", "放回")],
                    "event:48000": [("person", "杰罗", "进入")]}
        provider = Mock()
        provider.chat.return_value = {"model": "fixture", "request_id": "r1", "text": json.dumps({"groups": [
            {"kind": "person", "name": "玛拉", "aliases": ["队员玛拉"]},
            {"kind": "person", "name": "杰罗", "aliases": ["钥匙", "虚构名称"]},
        ]})}
        vector = np.array([1, 0, *([0] * 2046)], dtype="<f4")
        other = np.array([0, 1, *([0] * 2046)], dtype="<f4")
        provider.embed.return_value = vector.tolist()
        frames = ((0, vector.tobytes()), (26000, other.tobytes()))
        with TemporaryDirectory() as folder:
            cache = Path(folder) / "relations.sqlite3"
            layer = prepare_entity_layer(events, observed, provider, "fixture", cache, map)
            provider.chat.assert_called_once()
            self.assertEqual(provider.embed.call_count, 3)
            for call in provider.embed.call_args_list:
                self.assertEqual(call.kwargs["stage"], "index_embed_entity")
            provider.reset_mock()
            self.assertEqual(prepare_entity_layer(events, observed, provider, "fixture", cache, map), layer)
            self.assertFalse(provider.mock_calls)
        by_name = {record[2]: record for record in layer.entities}
        self.assertEqual(set(by_name), {"玛拉", "杰罗", "钥匙"})
        mara = by_name["玛拉"]
        self.assertEqual(mara[3], ("玛拉", "队员玛拉"))
        self.assertEqual(mara[4], 2)
        self.assertAlmostEqual(mara[5], log(4.0/2.5)+1)
        self.assertGreater(entity_idf(342, 212), 1.45)
        self.assertIn(("event:24000", mara[0], "归还"), layer.memberships)
        result = assemble_relations(events, frames, layer)
        self.assertEqual(result.adjacent, (("event:0", "event:24000"), ("event:24000", "event:48000")))
        vectors = dict(result.events)
        self.assertAlmostEqual(float(np.frombuffer(vectors["event:0"], dtype="<f4")[0]), 2**-0.5)
        self.assertEqual(vectors["event:24000"], other.tobytes())
        self.assertIsNone(vectors["event:48000"])

    def test_structured_empty_entities_are_not_replaced_by_unverified_prose(self):
        body, mentions = event_observation('{"description":"人物：身份不清的陌生人", "entities":[]}')
        self.assertEqual(mentions, {})
        provider = Mock()
        with TemporaryDirectory() as folder:
            result = prepare_entity_layer((("event:0", 0, 1000, body, None),), {"event:0": []}, provider,
                                          "fixture", Path(folder) / "relations.sqlite3", map)
        self.assertEqual(result.entities, ())
        self.assertFalse(provider.mock_calls)

    def test_provider_account_error_aborts_relation_build(self):
        event = ("event:0", 0, 2000, "当班人员交接。", None)
        observed = {"event:0": [("person", "玛拉", "交接"), ("person", "杰罗", "当班")]}
        provider = Mock()
        provider.chat.side_effect = ArkError(403, "Forbidden", "Account is unavailable")
        with TemporaryDirectory() as folder, self.assertRaises(ArkError):
            prepare_entity_layer((event,), observed, provider, "fixture", Path(folder) / "relations.sqlite3", map)
        provider.embed.assert_not_called()

    def test_filter_and_batch_by_kind_keep_originals_after_truncation(self):
        event = ("event:0", 0, 2000, "事件正文", None)
        people = [("person", f"角色代号{n}", "参加") for n in range(10)]
        props = [("object", f"重要道具{n}", "交接") for n in range(6)]
        noise = [("person", label, "") for label in ("穿防护服的年轻女队员", "路人", "他", "某位男子")]
        provider = Mock()
        batches = []

        def respond(_model, prompt, *, stage, low):
            self.assertEqual(stage, "index_relation_names")
            batch = json.loads(prompt.rsplit("资料：", 1)[-1])
            self.assertLessEqual(len(batch), 5)
            self.assertEqual(len({record["kind"] for record in batch}), 1)
            batches.append(batch)
            if len(batches) == 1:
                raise ArkError(200, "Incomplete", "Reply truncated")
            return {"text": '{"groups":[]}', "model": "fixture", "request_id": "r2"}

        provider.chat.side_effect = respond
        provider.embed.return_value = [0.125] * 2048
        with TemporaryDirectory() as folder, patch("app.dialogue.relation_ingest.NAME_BATCH_SIZE", 5):
            result = prepare_entity_layer((event,), {event[0]: people + props + noise}, provider, "fixture",
                                          Path(folder) / "relations.sqlite3", map)
        self.assertEqual(len(batches), 3)
        self.assertEqual([batch["status"] for batch in result.receipt["alias_batches"]].count("fallback"), 1)
        self.assertEqual({record[2] for record in result.entities}, {label for _, label, _ in people + props})

    def test_legacy_prose_uses_overlapping_dialogue_and_recovers_grounded_names(self):
        events = (("event:0", 1000, 4000, "车门被打开。", None),)
        dialogue = ((500, 1800, "蜜拉，帮我拿红色工具箱。"), (4400, 5200, "其他场景"))
        provider = Mock()

        def respond(_model, prompt, *, stage, low):
            self.assertEqual(stage, "index_relation_extract")
            self.assertIn("蜜拉，帮我拿红色工具箱", prompt)
            self.assertNotIn("其他场景", prompt)
            return {"model": "fixture", "request_id": "r3", "text": json.dumps({"events": [
                {"event_id": "event:0", "entities": [{"kind": "person", "name": "蜜拉", "role": "接话"},
                                                     {"kind": "object", "name": "红色工具箱", "role": "拿取"},
                                                     {"kind": "object", "name": "无来源物件", "role": "拿取"}]},
            ]})}

        provider.chat.side_effect = respond
        provider.embed.return_value = [0.125] * 2048
        with TemporaryDirectory() as folder:
            result = prepare_entity_layer(events, {}, provider, "fixture", Path(folder) / "relations.sqlite3", map,
                                          dialogue=dialogue)
        provider.chat.assert_called_once()
        self.assertEqual({record[2] for record in result.entities}, {"蜜拉", "红色工具箱"})

    def test_missing_postgres_graph_can_be_loaded_after_same_version_backfill(self):
        raw = np.asarray([0.125] * 2048, dtype="<f4").tobytes()
        graph = RelationRows((("person", "person", "蜜拉", ["蜜拉"], 1, entity_idf(1, 1), raw),),
                             (("event:0", raw),), (("event:0", "person", "接话"),), (), {})
        with patch("app.dialogue.relation_store.read_graph", side_effect=[None, graph]) as read:
            self.assertIsNone(pg_relations("test", "backfilled-version"))
            self.assertIn("person", pg_relations("test", "backfilled-version").entities)
            self.assertEqual(read.call_count, 2)

    def test_empty_graph_does_not_write_a_ready_manifest(self):
        db = Mock()
        db.execute.side_effect = [Mock(**{"fetchone.return_value": (None,)}), [("event:0",)]]
        self.assertIsNone(write_relations(db, "no-entities", RelationRows((), (("event:0", None),), (), (), {})))
        self.assertEqual(db.execute.call_count, 2)
        db.cursor.assert_not_called()


if __name__ == "__main__":
    unittest.main()
