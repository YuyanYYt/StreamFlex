"""Publication boundaries for Java-owned story versions, without a live model or database."""
from contextlib import nullcontext
import hashlib
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock, Mock, patch

from app import dialogue, story_media
from app.dialogue import store
from app.dialogue.provider import EMBED_MODEL
from app.dialogue.relation_ingest import RelationRows
from app.dialogue.schema import FRAME_ONLY, SCHEMA
from app.jobs import JobCancelled


URL = "https://example.test/fixture.mp4"
SHA = hashlib.sha256(b"original").hexdigest()
VERSION = "b" * 64
KEY = f"{SHA}:{VERSION}"
META = {"ready": "1", "source_sha256": SHA, "embedding_model": EMBED_MODEL, "embedding_scope": FRAME_ONLY}


class CandidatePublicationTests(unittest.TestCase):
    def setUp(self):
        scratch = self.enterContext(TemporaryDirectory())
        self.directory = Path(scratch)
        self.enterContext(patch.object(story_media, "_remote_directory", return_value=self.directory))
        self.old = self.directory / f"{SHA}.mp4"
        self.old.write_bytes(b"original")
        self.pointer = self.directory / "source.json"
        self.pointer.write_text(json.dumps({"digest": SHA, "etag": '"v1"'}))
        self.original_pointer = self.pointer.read_bytes()
        self.enterContext(patch.object(dialogue, "_story_root", return_value=self.directory))
        self.enterContext(patch.object(dialogue, "_database_settings", return_value=("test", "unused")))

    def remote(self, status, payload=b"replacement"):
        response = Mock(status=status)
        response.getheader.return_value = None
        response.read.side_effect = [payload, b""]
        connection = Mock()
        connection.getresponse.return_value = response
        self.enterContext(patch.object(story_media, "_public_connection", return_value=(connection, "/fixture.mp4")))
        self.enterContext(patch.object(story_media, "open_media",
                                       side_effect=lambda path: nullcontext(Mock(streams=Mock(video=[1])))))
        return connection

    def test_download_and_legacy_revalidation_never_promote_a_candidate(self):
        self.remote(200)
        candidate = story_media.story_source("", URL, candidate=True)
        digest = hashlib.sha256(b"replacement").hexdigest()
        self.assertEqual(candidate, self.directory / f"{digest}.mp4")
        self.assertEqual(self.pointer.read_bytes(), self.original_pointer)
        self.assertEqual(story_media.story_source("", URL, indexed_only=True), self.old)
        self.assertEqual(story_media.story_source("", URL, indexed_only=True, source_sha256=digest), candidate)
        with self.assertRaises(dialogue.IndexNotReady):
            story_media.story_source("", URL, indexed_only=True, source_sha256=digest, playback_digest=SHA)
        self.remote(200)
        with self.assertRaises(dialogue.IndexNotReady):
            story_media.story_source("", URL, indexed_only=True, revalidate=True)
        self.assertEqual(self.pointer.read_bytes(), self.original_pointer)
        candidate.write_bytes(b"different")
        with self.assertRaises(dialogue.IndexNotReady):
            story_media.story_source("", URL, indexed_only=True, source_sha256=digest)

    def test_candidate_validator_reuses_verified_bytes_without_changing_the_playback_pointer(self):
        first = self.remote(200)
        first.getresponse.return_value.getheader.side_effect = lambda field: '"v2"' if field == 'ETag' else None
        second_path = story_media.story_source("", URL, candidate=True)
        self.assertEqual(story_media.remote_metadata(self.directory, candidate=True)["effective_url"], URL)
        second = self.remote(304)
        self.assertEqual(story_media.story_source("", URL, candidate=True), second_path)
        second.request.assert_called_once_with("GET", "/fixture.mp4", headers={"If-None-Match": '"v2"'})
        self.assertEqual(story_media.story_source("", URL, indexed_only=True), self.old)
        self.assertEqual(self.pointer.read_bytes(), self.original_pointer)

    def test_new_remote_without_a_legacy_pointer_stays_private(self):
        separate = self.directory / "new-url"
        self.remote(200)
        with patch.object(story_media, "_remote_directory", return_value=separate):
            path = story_media.story_source("", URL, candidate=True)
            self.assertFalse((separate / "source.json").exists())
            with self.assertRaises(dialogue.IndexNotReady):
                story_media.story_source("", URL, indexed_only=True)
            self.assertEqual(story_media.story_source("", URL, indexed_only=True, source_sha256=path.stem), path)

    def test_not_modified_and_cancelled_download_preserve_legacy_snapshot(self):
        connection = self.remote(304)
        self.assertEqual(story_media.story_source("", URL, candidate=True), self.old)
        connection.request.assert_called_once_with("GET", "/fixture.mp4", headers={"If-None-Match": '"v1"'})
        download = self.remote(200)
        with self.assertRaises(JobCancelled):
            story_media.story_source("", URL, candidate=True, cancelled=lambda: download.getresponse.return_value.read.called)
        download.close.assert_called_once()
        self.assertEqual(self.pointer.read_bytes(), self.original_pointer)
        self.assertEqual(list(self.directory.glob("*.mp4")), [self.old])

    def test_exact_manifest_and_legacy_pointer_have_distinct_lookup_rules(self):
        db = MagicMock()
        with patch.object(dialogue.psycopg, "connect", return_value=nullcontext(db)):
            db.execute.return_value.fetchone.side_effect = [
                (VERSION, META, KEY), (True, True), None,
                (VERSION, {**META, "source_sha256": "a" * 64}, KEY),
                (VERSION, META, KEY), (True, False),
            ]
            self.assertEqual(dialogue.manifest("test", SHA, VERSION)["version_key"], KEY)
            self.assertNotIn("current_version", db.execute.call_args_list[0].args[0])
            self.assertEqual(db.execute.call_args_list[0].args[1], (SHA, VERSION))
            self.assertIsNone(dialogue.manifest("test", SHA))
            self.assertIn("current_version", db.execute.call_args_list[2].args[0])
            self.assertIsNone(dialogue.manifest("test", SHA, VERSION))
            self.assertIsNone(dialogue.manifest("test", SHA, VERSION))

    def test_catalog_reads_the_pinned_snapshot_and_validates_the_manifest(self):
        self.remote(200)
        path = story_media.story_source("", URL, candidate=True)
        request = SimpleNamespace(video_url=URL, local_path="", title="测试", source_sha256=path.stem,
                                  evidence_version=VERSION)
        source = SimpleNamespace(path=path, sha256=path.stem)
        db = MagicMock()
        key = f"{path.stem}:{VERSION}"
        db.execute.return_value.fetchone.side_effect = [
            (VERSION, {**META, "source_sha256": path.stem}, key), (True, True), (VERSION, META, key),
        ]
        db.execute.return_value.fetchall.return_value = [
            ("frame", 0, 1, "", "frame.jpg"), ("scene", 0, 1000, "场景", ""),
        ]
        with patch.object(dialogue.psycopg, "connect", side_effect=lambda dsn: nullcontext(db)), \
                patch.object(dialogue, "_source", return_value=source) as describe:
            _, segments, frames = dialogue.catalog_material(request)
            describe.assert_called_once_with(path, "测试")
            self.assertEqual(segments[0]["description"], "场景")
            self.assertEqual(frames, [(0, "frame.jpg")])
            self.assertEqual(db.execute.call_args_list[1].args[1], (path.stem, VERSION))
            with self.assertRaises(dialogue.IndexNotReady):
                dialogue.catalog_material(request)

    def test_chat_rechecks_the_pin_before_delivering_citations(self):
        source = SimpleNamespace(path=self.old, sha256=SHA, duration_ms=1000)
        version = {"version_key": KEY, "evidence_version": VERSION, "relation_graph": None}
        with patch.object(dialogue, "_source", return_value=source), \
                patch.object(dialogue, "manifest", side_effect=[version, None]) as lookup, \
                patch.object(dialogue, "Provider"), patch.object(dialogue, "published_relations", return_value=None), \
                patch.object(dialogue, "run", return_value={"answer": "已核实。"}) as run, \
                patch.object(dialogue, "cards", return_value=[]) as cards, patch.object(dialogue, "save") as save:
            with self.assertRaises(dialogue.IndexNotReady):
                dialogue.answer_film("media", "测试", self.old, "发生了什么？",
                                     source_sha256=SHA, evidence_version=VERSION)
            self.assertEqual(run.call_args.kwargs["pg_store"].key, KEY)
            self.assertEqual(cards.call_args.args[1], KEY)
            self.assertEqual([call.args for call in lookup.call_args_list], [("test", SHA, VERSION)] * 2)
            save.assert_not_called()

    def test_force_or_changed_bytes_bypass_the_previous_version_and_use_a_private_stage(self):
        source = SimpleNamespace(sha256=SHA)
        with patch.object(dialogue, "_source", return_value=source), \
                patch.object(dialogue, "film_lock", side_effect=lambda *a, **kw: nullcontext()), \
                patch.object(dialogue, "manifest") as lookup, patch.object(dialogue, "Provider"), \
                patch.object(dialogue, "build", return_value=(self.old, {"index_sha256": VERSION})) as build, \
                patch.object(dialogue, "publish", return_value={}) as publish, patch.object(dialogue, "save"):
            for force, previous in [(True, SHA), (True, SHA), (False, "a" * 64)]:
                result = dialogue.index_film("测试", self.old, Mock(), candidate=True, force=force,
                                             source_sha256=previous, evidence_version="c" * 64)
                self.assertEqual(result, {"source_sha256": SHA, "evidence_version": VERSION})
                self.assertTrue(publish.call_args.kwargs["candidate"])
            lookup.assert_not_called()
            folders = [call.args[1] for call in build.call_args_list]
            self.assertEqual(len(set(folders)), 3)
            self.assertTrue(all("candidates" in folder.parts for folder in folders))

    def test_reuse_never_backfills_a_published_graph_in_place(self):
        existing = {"version_key": KEY, "evidence_version": VERSION, "embedding_scope": FRAME_ONLY,
                    "relation_graph": {"entities": 1}}
        with patch.object(dialogue, "_source", return_value=SimpleNamespace(sha256=SHA)), \
                patch.object(dialogue, "film_lock", side_effect=lambda *a, **kw: nullcontext()), \
                patch.object(dialogue, "manifest", return_value=existing) as lookup, \
                patch.object(dialogue, "read_graph", return_value=Mock()), \
                patch.object(dialogue, "attach_relations") as attach, \
                patch.object(dialogue, "reuse_frame_index", return_value="c" * 64) as copy:
            result = dialogue.index_film("测试", self.old, Mock(), candidate=True,
                                         source_sha256=SHA, evidence_version=VERSION)
            lookup.assert_called_once_with("test", SHA, VERSION)
            self.assertEqual(result["evidence_version"], VERSION)
            copy.assert_not_called()
            existing["relation_graph"] = None
            result = dialogue.index_film("测试", self.old, Mock(), candidate=True)
            self.assertEqual(result["evidence_version"], "c" * 64)
            self.assertTrue(copy.call_args.kwargs["candidate"])
            attach.assert_not_called()

    def test_replaying_a_sealed_candidate_neither_rewrites_existing_relations_nor_activates(self):
        database = self.directory / "sealed.sqlite3"
        db = sqlite3.connect(database)
        try:
            db.executescript(SCHEMA)
            db.executemany("INSERT INTO meta VALUES (?,?)", META.items())
            db.commit()
        finally:
            db.close()
        seal = {"source_sha256": SHA, "index_sha256": VERSION, "embedding_scope": FRAME_ONLY,
                "groups": {"frame": 1}, "vector_rows": 1, "relations": Mock()}
        pg = MagicMock()
        pg.execute.return_value.fetchone.side_effect = [(META,), (0,), (0,), ("test",)] * 2
        with patch.object(store.psycopg, "connect", side_effect=lambda dsn: nullcontext(pg)), \
                patch.object(store, "prepare_publication"), patch.object(store, "verify_version", return_value=1), \
                patch.object(store, "write_relations") as write, patch.object(store, "activate") as activate:
            store.publish(database, seal, "test", candidate=True)
            activate.assert_not_called()
            write.assert_not_called()
            store.publish(database, seal, "test")
            activate.assert_called_once_with(pg, SHA, KEY)
            write.assert_called_once_with(pg, KEY, seal["relations"])

    def test_graph_repair_copies_evidence_and_only_writes_relations_on_a_new_version(self):
        pg = MagicMock()
        pg.execute.return_value.__iter__.side_effect = lambda: iter([("frame", 1), ("event", 1)])
        pg.execute.return_value.fetchone.side_effect = [
            (META,), None, None, (1, 1), (1, 1),
            (META,), (META,), None, (1, 1), (1, 1),
        ]
        graph = RelationRows((("id", "person", "姓名", ["姓名"], 1, 1.0, b"vector"),),
                             (("event:1", b"vector"),), (("event:1", "id", "主角"),), (), {})
        source = SimpleNamespace(path=self.old, sha256=SHA)
        previous = {"version_key": KEY, "evidence_version": VERSION}
        with patch.object(store.psycopg, "connect", side_effect=lambda dsn: nullcontext(pg)), \
                patch.object(store, "prepare_publication"), patch.object(store, "verify_version"), \
                patch.object(store, "write_relations") as write, patch.object(store, "activate") as activate:
            first = store.reuse_frame_index(source, previous, "test", relations=graph, candidate=True)
            again = store.reuse_frame_index(source, previous, "test", relations=graph, candidate=True)
            self.assertEqual(first, again)
            self.assertNotEqual(first, VERSION)
            write.assert_called_once_with(pg, f"{SHA}:{first}", graph)
            activate.assert_not_called()
            self.assertFalse(any("current_version" in call.args[0] for call in pg.execute.call_args_list))

    def test_waiting_for_build_or_schema_locks_can_be_cancelled(self):
        db = MagicMock()
        db.execute.return_value.fetchone.return_value = (False,)
        with patch.object(dialogue.psycopg, "connect", return_value=nullcontext(db)):
            with self.assertRaises(JobCancelled), dialogue.film_lock("test", "build:" + SHA, cancelled=lambda: True):
                self.fail("cancelled job entered the build")
            with self.assertRaises(JobCancelled):
                store.prepare_publication(db, cancelled=lambda: True)
        self.assertEqual(len(db.execute.call_args_list), 2)
        self.assertTrue(all("pg_try_advisory" in call.args[0] for call in db.execute.call_args_list))
