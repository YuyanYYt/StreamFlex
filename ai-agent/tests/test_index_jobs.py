import threading
import time
import unittest
from unittest.mock import patch

from app.jobs import (
    STATUS_FAILED,
    STATUS_SUCCEEDED,
    IndexJobManager,
    JobQueueFullError,
)


def wait_until_finished(manager: IndexJobManager, job_id: str, timeout: float = 5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        job = manager.snapshot(job_id)
        if job is not None and job.finished:
            return job
        time.sleep(0.01)
    raise AssertionError("job did not finish in time")


class IndexJobManagerTests(unittest.TestCase):

    def test_progress_is_reported_and_result_is_kept(self) -> None:
        release = threading.Event()
        reached = threading.Event()

        def runner(payload, progress):
            progress("VISUAL", 40, "片段理解 2/5")
            reached.set()
            release.wait(2)
            progress("AUDIO", 10, "迟到的低进度不应回退")
            return {"echo": payload}

        manager = IndexJobManager(runner, max_workers=1)
        job = manager.submit("video-1")
        self.assertTrue(reached.wait(2))
        running = manager.snapshot(job.job_id)
        self.assertEqual("VISUAL", running.stage)
        self.assertEqual(40, running.progress)
        release.set()

        finished = wait_until_finished(manager, job.job_id)
        self.assertEqual(STATUS_SUCCEEDED, finished.status)
        self.assertEqual(100, finished.progress)
        self.assertEqual({"echo": "video-1"}, finished.result)

    def test_failures_surface_a_described_error(self) -> None:
        def runner(payload, progress):
            raise RuntimeError("未能从视频中解码出任何画面")

        manager = IndexJobManager(runner, describe_error=lambda error: f"失败：{error}")
        job = manager.submit("video-2")
        finished = wait_until_finished(manager, job.job_id)
        self.assertEqual(STATUS_FAILED, finished.status)
        self.assertEqual("失败：未能从视频中解码出任何画面", finished.error)
        self.assertIsNone(finished.result)

    def test_queue_limit_rejects_new_jobs(self) -> None:
        release = threading.Event()
        manager = IndexJobManager(
            lambda payload, progress: release.wait(2),
            max_workers=1,
            max_pending=2,
        )
        manager.submit("a")
        manager.submit("b")
        with self.assertRaises(JobQueueFullError):
            manager.submit("c")
        release.set()

    def test_executor_rejection_restores_queue_capacity(self):
        manager = IndexJobManager(lambda payload, progress: payload, max_pending=1)
        with patch.object(manager._executor, "submit", side_effect=RuntimeError("not available")):
            with self.assertRaisesRegex(RuntimeError, "not available"):
                manager.submit("first")
        job = manager.submit("second")
        self.assertEqual("second", wait_until_finished(manager, job.job_id).result)

    def test_unknown_job_returns_none(self) -> None:
        manager = IndexJobManager(lambda payload, progress: None)
        self.assertIsNone(manager.snapshot("job-missing"))


if __name__ == "__main__":
    unittest.main()
