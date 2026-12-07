import hashlib
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from app import dialogue
from app.causal import cloud
from app.dialogue import fast, route
from app.dialogue.intent import QuestionIntent


class ParallelRetrievalTests(unittest.TestCase):
    def test_review_targets_merge_after_clipping_to_the_picture_track(self):
        index = Mock(duration=30000, meta={"video_start_ms": 10000, "video_end_ms": 12000})
        index.center.side_effect = lambda _row, _hint, at: at
        targets = [
            {"ref": "E1", "hint": "看左手", "mode": "frames", "at_ms": 6000},
            {"ref": "E1", "hint": "看右手", "mode": "frames", "at_ms": 7000},
        ]
        planned = route.review_targets(index, {"E1": object()}, targets)
        self.assertEqual([(x["left"], x["right"], x["mode"], x["hint"]) for x in planned],
                         [(10000, 12000, "frames", "看左手；看右手")])
        targets[1]["mode"] = "audio"
        planned = route.review_targets(index, {"E1": object()}, targets)
        self.assertEqual([(x["left"], x["right"], x["mode"]) for x in planned],
                         [(10000, 12000, "frames"), (1000, 13000, "audio")])

    def test_index_hash_check_and_retrieval_match_serial_reference(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root / "original.mp4"
            video.write_bytes(b"story")
            sha = hashlib.sha256(b"story").hexdigest()
            loading = Barrier(2)
            scores = {"frame:2000": 0.36, "frame:4000": 0.35, "frame:9000": 0.29}

            class Store:
                def load(self):
                    loading.wait(timeout=5)
                    meta = {"ready": "1", "embedding_model": "doubao-embedding-vision-251215",
                            "duration_ms": "12000", "source_sha256": sha}
                    rows = [dict(id=label, kind="asr", start_ms=index * 1000, end_ms=index * 1000 + 100,
                                 body=body, asset_path="", source="原声")
                            for index, (label, body) in enumerate([
                                ("a", "孩子上学"), ("b", "孩子上学去"), ("c", "黄昏的村庄"),
                            ])]
                    rows.extend(dict(id=f"frame:{time}", kind="frame", start_ms=time, end_ms=time + 1,
                                     body="", asset_path="", source="原画帧") for time in (2000, 4000, 9000))
                    return meta, rows

                def similarities(self, vector, source):
                    self.vector_count = len(vector)
                    return scores

            def checksum(*_args):
                loading.wait(timeout=5)
                return sha

            store = Store()
            with patch.object(route, "file_digest", side_effect=checksum):
                index = route.Index(root / "unused.sqlite", video, pg_store=store)
            vector = [1.0] + [0.0] * 2047
            serial = index.search("孩子上学", vector)
            simultaneous = Barrier(2)
            get_keywords = index.keyword_scores

            def keywords(query):
                simultaneous.wait(timeout=5)
                return get_keywords(query)

            def embed(_query):
                simultaneous.wait(timeout=5)
                return vector

            with patch.object(index, "keyword_scores", side_effect=keywords):
                concurrent, _, _ = route.retrieve(index, "孩子上学", embed)
            self.assertEqual(concurrent, serial)
            self.assertEqual([row.id for row, _ in concurrent], ["frame:2000", "a", "b"])
            self.assertEqual([(score["vector"], score["keyword"]) for _, score in concurrent],
                             [(True, False), (False, True), (False, True)])

    def test_index_shares_source_digest_and_rechecks_a_same_size_replacement(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            video = root / "original.mp4"
            video.write_bytes(b"story")
            original_stamp = video.stat()
            store = Mock()
            sha = hashlib.sha256(b"story").hexdigest()
            store.load.return_value = (
                {"ready": "1", "embedding_model": "doubao-embedding-vision-251215",
                 "duration_ms": "1000", "source_sha256": sha},
                [dict(id="caption", kind="subtitle", start_ms=0, end_ms=100, body="字幕",
                      asset_path="", source="字幕")])

            with patch.object(cloud.hashlib, "file_digest", wraps=cloud.hashlib.file_digest) as file_reads:
                self.assertEqual(cloud.file_digest(video), sha)
                self.assertEqual(route.Index(root / "unused.sqlite", video, pg_store=store).sha, sha)
                self.assertEqual(file_reads.call_count, 1)
                replacement = root / "replacement.mp4"
                replacement.write_bytes(b"wrong")
                os.utime(replacement, ns=(original_stamp.st_atime_ns, original_stamp.st_mtime_ns))
                replacement.replace(video)
                with self.assertRaisesRegex(ValueError, "Source video checksum differs"):
                    route.Index(root / "unused.sqlite", video, pg_store=store)
                self.assertEqual(file_reads.call_count, 2)

    def test_frame_expansion_keeps_all_overlapping_clips_and_pinned_sources(self):
        def record(ident, kind, start, end, text=""):
            return dict(id=ident, kind=kind, start_ms=start, end_ms=end, body=text, asset_path="", source=kind)

        with TemporaryDirectory() as tmp:
            video = Path(tmp) / "original.mp4"
            video.write_bytes(b"story")
            sha = hashlib.sha256(b"story").hexdigest()
            store = Mock()
            store.load.return_value = (
                {"ready": "1", "embedding_model": "doubao-embedding-vision-251215", "source_sha256": sha,
                 "duration_ms": "30000", "video_end_ms": "30000", "embedding_scope": "frames"},
                [record("frame", "frame", 4000, 4001), record("scene", "scene", 0, 27000),
                 record("before", "clip", 2000, 4000), record("crosses", "clip", 3000, 5000),
                 record("same", "clip", 4000, 6000), record("next", "clip", 5000, 7000),
                 record("after", "clip", 6000, 8000), record("subtitle", "subtitle", 3950, 4100, "快走"),
                 record("source", "asr", 9700, 9900, "来源关系指定的原话")],
            )
            store.source_links.return_value = [("frame", "source")]
            index = route.Index(Path(tmp) / "unused.sqlite", video, pg_store=store)
            frame = index.by_id["frame"]
            rows = index.related_evidence(frame, index.source_links([frame]))
            store.source_links.assert_called_once_with(["frame"])
            self.assertEqual([row.id for row in rows if row.kind == "clip"], ["crosses", "same", "next"])
            self.assertEqual({row.id for row in rows if row.kind in route.RAW_TEXT}, {"subtitle", "source"})
            windows = route.review_targets(index, {"E1": index.by_id["crosses"]}, [{"ref": "E1"}])
            self.assertEqual(windows[0]["mode"], "video")
            self.assertLess(windows[0]["left"], 4000)
            self.assertGreater(windows[0]["right"], 4000)

    def test_missing_frame_exports_remain_in_planned_time_order(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            original = root / "source.mp4"
            earlier = root / "known.jpg"
            earlier.touch()
            both_exports = Barrier(2)

            def export(cmd, **_kwargs):
                both_exports.wait(timeout=5)
                Path(cmd[-1]).write_bytes(b"frame")

            known = SimpleNamespace(start_ms=2000, asset_path=str(earlier))
            with patch.object(route, "ffmpeg", return_value="ffmpeg"), patch.object(route.subprocess, "run", side_effect=export):
                media, times = route.extract_media(original, root / "output", 0, 6000, "frames", [known])
            self.assertEqual(times, [0, 2000, 4000])
            self.assertEqual([path.name for path in media["images"]], ["000000000.jpg", "known.jpg", "000004000.jpg"])


    def test_retrieval_preserves_the_final_model_input(self):
        reference_map = {"D001": [{"id": "line-0", "start_ms": 0, "end_ms": 800, "source": "字幕"}]}
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            provider = Mock()
            provider.embed_query.return_value = [1.0] + [0.0] * 2047
            provider.chat.return_value = {"text": '{"status":"answer","basis":"dialogue","answer":"看见了。","refs":["D001"]}',
                                          "request_id": "fixed", "model": "fixture"}
            row = route.Row("scene:0", "scene", 0, 1000, "固定的场景内容", "", "", set())
            scores = {"vector": True, "keyword": False, "weighted_terms": 0, "cosine": 0.86}
            index = Mock(sha="fixed")
            index.search.return_value = [(row, scores)]

            def run(name):
                return fast.run(root / "unused.db", root / "unused.mp4", "刚才发生什么？", "model", root / name,
                                provider, gate_model="gate", pg_store=None)

            def serial(index, question, embedder):
                return index.search(question, embedder(question)), 0, 0

            intent = QuestionIntent(evidence="dialogue", scope="whole", attitude_change=False)
            with patch.object(fast, "classify", return_value=(intent, "unit")), patch.object(fast, "Index", return_value=index), patch.object(
                    fast, "collect_dialogue",
                    return_value=("D001 固定对白", reference_map.copy(), {"subtitle_rows": 1})):
                with patch.object(fast, "retrieve", side_effect=serial):
                    baseline = run("serial")
                after = run("parallel")
            self.assertEqual((root / "serial/model-input.txt").read_bytes(),
                             (root / "parallel/model-input.txt").read_bytes())
            self.assertEqual(baseline["citation_ranges"], after["citation_ranges"])
            self.assertEqual(baseline["answer"], after["answer"])
            self.assertEqual(provider.chat.call_count, 2)

    def test_parallel_thumbnails_keep_citation_order_and_duplicate_refs(self):
        independent = Barrier(2)

        def thumbnail(path):
            independent.wait(timeout=5)
            return f"thumbnail:{path}"

        connection = Mock()

        def query(sql, args):
            if "kind='frame'" in sql:
                return Mock(fetchone=lambda: (f"{args[-1]}.jpg",))
            return Mock(fetchone=lambda: ("台词标题",))

        connection.execute.side_effect = query
        client = Mock()
        client.__enter__ = Mock(return_value=connection)
        client.__exit__ = Mock(return_value=False)
        items = [
            {"start_ms": 0, "end_ms": 100, "title": "剧情对白 D001", "ref": "D001"},
            {"start_ms": 200, "end_ms": 500, "title": "查看其他线索", "ref": "E1"},
            {"start_ms": 0, "end_ms": 100, "title": "同一片段", "ref": "E2"},
        ]
        with patch.object(dialogue.psycopg, "connect", return_value=client), \
                patch.object(dialogue, "_thumbnail", side_effect=thumbnail):
            cards = dialogue.cards("dsn", "version", "film", items)
        self.assertEqual([card["id"] for card in cards], ["C1", "C2"])
        self.assertEqual([card["title"] for card in cards], ["台词标题", "查看其他线索"])
        self.assertEqual([card["refs"] for card in cards], [["D001", "E2"], ["E1"]])
        self.assertEqual([card["thumbnail"] for card in cards], ["thumbnail:50.jpg", "thumbnail:350.jpg"])

    def test_all_cards_beyond_fourth_receive_thumbnails_and_deduplicate_same_frame(self):
        encoded_calls = []

        def thumbnail(path):
            encoded_calls.append(path)
            return f"data:image/jpeg;base64,{path}"

        connection = Mock()
        connection.execute.side_effect = lambda sql, args: (
            Mock(fetchone=lambda: (f"frame-{args[-1] // 10000}.jpg",))
            if "kind='frame'" in sql
            else Mock(fetchone=lambda: ("台词",))
        )
        client = Mock()
        client.__enter__ = Mock(return_value=connection)
        client.__exit__ = Mock(return_value=False)
        items = [
            {"start_ms": index * 5000, "end_ms": index * 5000 + 1000, "title": f"片段{index}", "ref": f"E{index}"}
            for index in range(8)
        ]
        with patch.object(dialogue.psycopg, "connect", return_value=client), \
                patch.object(dialogue, "_thumbnail", side_effect=thumbnail):
            result = dialogue.cards("dsn", "version", "film", items)
        self.assertEqual(len(result), 8)
        self.assertTrue(all(card["thumbnail"] and card["thumbnail"].startswith("data:image/jpeg;base64,") for card in result))
        self.assertEqual(len(encoded_calls), 4)
