"""Exercise durable submissions without starting the application's data services."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
import time
import unittest
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app import main
from app.agent import StreamFlexAgent
from app.dialogue import ingest
from app.jobs import IndexJobManager, JobCancelled, JobConflict, JobQueueFullError
from app.models import IndexVideoRequest, IndexVideoResponse, StoryChatRequest, StoryIndexRequest

STORY_ID = "idx-" + "a" * 32 + "-1-story"
CATALOG_ID = "idx-" + "a" * 32 + "-1-catalog"
VERSION = {"source_sha256": "a" * 64, "evidence_version": "b" * 64}


def story_request(job_id=STORY_ID, **kwargs):
    return StoryIndexRequest(client_job_id=job_id, title="fixture", local_path="/fixture.mp4", **kwargs)


def wait_for(manager, job_id, stage=None):
    deadline = time.monotonic() + 4
    while time.monotonic() < deadline:
        job = manager.snapshot(job_id)
        if job and (job.finished if stage is None else job.stage == stage):
            return job
        time.sleep(0.01)
    raise AssertionError(f"timed out waiting for {job_id} {stage}")


class JobProtocolTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def manager(self, run, name="story", **kwargs):
        manager = IndexJobManager(run, ledger_path=self.folder / (name + ".sqlite3"), **kwargs)
        self.addCleanup(manager._executor.shutdown)
        return manager

    def test_concurrent_retries_share_one_execution_and_restart_replays_the_receipt(self):
        release = Event()
        run = Mock(side_effect=lambda *_: (release.wait(3), VERSION)[1])
        manager = self.manager(run, max_pending=1)
        request = story_request(timeout_seconds=30)
        with ThreadPoolExecutor(max_workers=4) as pool:
            replies = list(pool.map(manager.submit, [request] * 8))
        self.assertEqual({job.job_id for job in replies}, {STORY_ID})
        with self.assertRaises(JobConflict):
            manager.submit(request.model_copy(update={"title": "different film"}))
        self.assertEqual(manager.submit(story_request(timeout_seconds=1)).job_id, STORY_ID)
        release.set()
        self.assertEqual(wait_for(manager, STORY_ID).result, VERSION)
        restored = self.manager(run)
        self.assertEqual(restored.snapshot(STORY_ID).result, VERSION)
        self.assertEqual(restored.submit(request).result, VERSION)
        self.assertEqual(restored.cancel(STORY_ID).status, "SUCCEEDED")
        with self.assertRaises(JobConflict):
            restored.submit(request.model_copy(update={"title": "different film"}))
        self.assertEqual(run.call_count, 1)

    def test_running_cancel_waits_for_exit_and_suppresses_late_success(self):
        started, release = Event(), Event()

        def run(_request, progress):
            started.set()
            release.wait(3)
            self.assertTrue(progress.cancelled())
            return VERSION

        manager = self.manager(run, max_pending=1)
        manager.submit(story_request())
        self.assertTrue(started.wait(2))
        for _ in range(2):
            job = manager.cancel(STORY_ID)
            self.assertEqual((job.status, job.stage), ("RUNNING", "CANCELLING"))
        with self.assertRaises(JobQueueFullError):
            manager.submit(story_request("other"))
        release.set()
        job = wait_for(manager, STORY_ID)
        self.assertEqual((job.status, job.stage, job.result), ("FAILED", "CANCELLED", None))
        self.assertEqual(self.manager(run).snapshot(STORY_ID).stage, "CANCELLED")
        with self.assertRaises(JobConflict):
            self.manager(run).submit(story_request().model_copy(update={"force": True}))

    def test_cancel_before_submit_and_queued_cancel_never_start_workers(self):
        release = Event()
        run = Mock(side_effect=lambda *_: release.wait(3))
        manager = self.manager(run, max_workers=1, max_pending=2)
        self.assertEqual(manager.cancel(STORY_ID).stage, "CANCELLED")
        self.assertEqual(self.manager(run).submit(story_request()).stage, "CANCELLED")
        manager.submit(story_request("busy"))
        manager.submit(story_request("queued"))
        self.assertEqual(manager.cancel("queued").stage, "CANCELLED")
        self.assertEqual(manager.cancel("queued").stage, "CANCELLED")
        release.set()
        wait_for(manager, "busy")
        self.assertEqual(run.call_count, 1)

    def test_deadline_includes_queue_time_and_does_not_release_a_blocked_worker(self):
        release, started = Event(), Event()

        def run(_request, _progress):
            started.set()
            release.wait(4)
            return VERSION

        manager = self.manager(run, max_workers=1, max_pending=2)
        manager.submit(story_request(timeout_seconds=1))
        self.assertTrue(started.wait(2))
        manager.submit(story_request("queued", timeout_seconds=1))
        self.assertEqual(wait_for(manager, STORY_ID, "CANCELLING").status, "RUNNING")
        self.assertEqual(wait_for(manager, "queued").stage, "CANCELLED")
        self.assertEqual(len(manager._active), 1)
        release.set()
        self.assertIn("超时", wait_for(manager, STORY_ID).error)

    def test_unknown_previous_process_is_never_relaunched_and_cancel_fences_its_receipt(self):
        started, release = Event(), Event()

        def run(_request, _progress):
            started.set()
            release.wait(3)
            return VERSION

        owner = self.manager(run)
        owner.submit(story_request())
        self.assertTrue(started.wait(2))
        other = self.manager(Mock(side_effect=AssertionError("unexpected second execution")))
        with self.assertRaises(JobConflict):
            other.snapshot(STORY_ID)
        with self.assertRaises(JobConflict):
            other.submit(story_request())
        with self.assertRaises(JobConflict):
            other.cancel(STORY_ID)
        release.set()
        self.assertEqual(wait_for(owner, STORY_ID).stage, "CANCELLED")
        self.assertEqual(other.snapshot(STORY_ID).stage, "CANCELLED")

    def test_missing_terminal_receipt_never_returns_success_or_allows_reexecution(self):
        release = Event()
        run = Mock(side_effect=lambda *_: release.wait(3))
        manager = self.manager(run, max_workers=1, max_pending=2)
        manager.submit(story_request("busy"))
        manager.submit(story_request())
        try:
            with patch.object(manager._ledger, "finish", side_effect=OSError("disk full")), \
                    self.assertLogs("app.jobs", level="ERROR"), self.assertRaises(JobConflict):
                manager.cancel(STORY_ID)
            for reader in (manager, self.manager(run)):
                with self.assertRaises(JobConflict):
                    reader.snapshot(STORY_ID)
                with self.assertRaises(JobConflict):
                    reader.submit(story_request())
                with self.assertRaises(JobConflict):
                    reader.cancel(STORY_ID)
        finally:
            release.set()
        wait_for(manager, "busy")
        self.assertEqual(run.call_count, 1)

    def test_pending_subprocess_and_async_asr_are_joined_before_cancellation_returns(self):
        with patch.object(ingest.subprocess, "Popen") as popen:
            process = popen.return_value.__enter__.return_value
            process.poll.return_value = None
            with self.assertRaises(JobCancelled):
                ingest.run_process(["fixture"], timeout=10, cancelled=Mock(side_effect=[False, True]))
            process.kill.assert_called_once()
            process.wait.assert_called_once()

        started, finished = Event(), Event()

        async def transcribe(_folder):
            started.set()
            try:
                await asyncio.sleep(3)
            finally:
                finished.set()

        with patch("app.dialogue.seed_asr.transcribe", transcribe), self.assertRaises(JobCancelled):
            asyncio.run(ingest.transcribe_with_cancellation(self.folder, started.is_set))
        self.assertTrue(finished.is_set())

    def test_progress_after_cancellation_and_fallback_do_not_issue_more_provider_calls(self):
        cancelled = Event()
        calls = []

        def work(item):
            calls.append(item)
            cancelled.set()
            return item

        with ThreadPoolExecutor(max_workers=1) as pool, self.assertRaises(JobCancelled):
            list(ingest.parallel_results(pool, work, range(20), 4, cancelled=cancelled.is_set))
        self.assertEqual(calls, [0])
        agent = StreamFlexAgent.__new__(StreamFlexAgent)
        agent.embedding_model = "test"
        agent.embedding_multimodal = False
        agent._embed_text_batches = Mock(side_effect=JobCancelled())
        agent._local_vector = Mock()
        with self.assertRaises(JobCancelled):
            agent._embed(["one"])
        agent._local_vector.assert_not_called()

    def test_legacy_jobs_stay_in_memory(self):
        manager = self.manager(lambda *_: VERSION)
        with self.assertRaises(ValidationError):
            story_request("capabilities")
        self.assertIsNone(manager.cancel("missing"))
        job = manager.submit(story_request(None))
        with self.assertRaises(ValidationError):
            story_request(job.job_id)
        self.assertTrue(job.job_id.startswith("job-"))
        self.assertEqual(wait_for(manager, job.job_id).result, VERSION)
        self.assertEqual(list(self.folder.iterdir()), [])

    def test_routes_are_authenticated_and_catalog_receipt_survives_restart(self):
        client = TestClient(main.app)
        self.addCleanup(client.close)
        story = self.manager(lambda *_: VERSION)
        catalog = self.manager(main.build_catalog_index, "catalog")
        result = IndexVideoResponse(summary="summary", plot="plot", genres=[], tags=[], characters=[],
                                    safety_notes=[], chapters=[], chunks=[], model="fixture", sampling_mode="fixture",
                                    embedding_model="fixture", embedding_dimensions=2, pipeline_version="fixture")
        headers = {"X-Agent-Token": "fixture"}
        request = IndexVideoRequest(knowledge_id="kb", title="title", local_path="/fixture.mp4",
                                    client_job_id=CATALOG_ID, **VERSION)
        with patch.dict("os.environ", AGENT_INTERNAL_TOKEN="fixture"), \
                patch.object(main, "get_agent") as agent, \
                patch.object(main, "get_index_jobs", return_value=catalog) as catalog_manager, \
                patch.object(main, "get_story_index_jobs", return_value=story):
            agent.return_value.index_video.return_value = result
            caps = "/v1/index-jobs/capabilities"
            self.assertEqual(client.get(caps).status_code, 401)
            self.assertEqual(client.get(caps, headers=headers).json(),
                             {"candidatePublication": True, "cancellation": True})
            for prefix, payload, manager, status in [("/v1/story-index-jobs", story_request(), story, 202),
                                                     ("/v1/index-jobs", request, catalog, 200)]:
                path = prefix + "/" + payload.client_job_id
                self.assertEqual(client.post(path + "/cancel").status_code, 401)
                body = payload.model_dump(by_alias=True)
                self.assertEqual(client.post(prefix, json=body, headers=headers).status_code, status)
                wait_for(manager, payload.client_job_id)
                response = client.get(path, headers=headers).json()
                self.assertEqual(response["sourceSha256"], VERSION["source_sha256"])
                self.assertEqual(response["evidenceVersion"], VERSION["evidence_version"])
                self.assertEqual(client.post(path + "/cancel", headers=headers).json(), response)
                self.assertEqual(client.post(prefix, json={**body, "title": "other"}, headers=headers).status_code, 409)
            catalog_manager.return_value = self.manager(Mock(), "catalog")
            self.assertEqual(client.get("/v1/index-jobs/" + CATALOG_ID, headers=headers).json()["result"]["summary"], "summary")
            agent.return_value.index_video.assert_called_once()

    def test_candidate_hint_is_not_used_as_the_new_download_and_chat_pins_both_versions(self):
        request = story_request(**VERSION)
        with patch("app.story_media.story_source", return_value=Path("/source")) as source, \
                patch("app.dialogue.index_film", return_value=VERSION) as build:
            self.assertEqual(main.build_story_index(request, lambda *_: None), VERSION)
            self.assertTrue(source.call_args.kwargs["candidate"])
            self.assertNotIn("source_sha256", source.call_args.kwargs)
            self.assertTrue(build.call_args.kwargs["candidate"])
            self.assertEqual(build.call_args.kwargs["evidence_version"], VERSION["evidence_version"])
        question = dict(media_id="media", title="title", video_url="https://example.test/movie",
                        messages=[{"role": "user", "content": "这一幕发生了什么？"}])
        with self.assertRaises(ValidationError):
            StoryChatRequest(**question, source_sha256=VERSION["source_sha256"])
        with patch("app.story_media.story_source", return_value=Path("/source")) as source, \
                patch("app.dialogue.answer_film", return_value={"answer": "ok", "citations": [], "model": "mock"}) as answer:
            main.answer_current_film(StoryChatRequest(**question, **VERSION))
            self.assertEqual(source.call_count, 2)
            for call in source.call_args_list:
                self.assertEqual(call.kwargs["source_sha256"], VERSION["source_sha256"])
                self.assertFalse(call.kwargs["revalidate"])
            self.assertEqual(answer.call_args.kwargs["evidence_version"], VERSION["evidence_version"])
