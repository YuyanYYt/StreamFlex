"""In-memory background jobs for long-running video indexing.

The Java backend submits a job, then polls its stage and progress. Results are
kept for a while after completion so a slow poller still receives them.
"""

from __future__ import annotations

import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from typing import Any, Callable

logger = logging.getLogger(__name__)

STATUS_QUEUED = "QUEUED"
STATUS_RUNNING = "RUNNING"
STATUS_SUCCEEDED = "SUCCEEDED"
STATUS_FAILED = "FAILED"

ProgressCallback = Callable[[str, int, str], None]


@dataclass
class JobState:
    job_id: str
    status: str = STATUS_QUEUED
    stage: str = "QUEUED"
    progress: int = 0
    message: str = "等待解析"
    result: Any = None
    error: str = ""
    created_at: float = field(default_factory=time.time)
    updated_at: float = field(default_factory=time.time)

    @property
    def finished(self) -> bool:
        return self.status in (STATUS_SUCCEEDED, STATUS_FAILED)


class JobQueueFullError(RuntimeError):
    pass


class IndexJobManager:
    """Runs ``runner(payload, progress)`` on a small worker pool and tracks state."""

    def __init__(
        self,
        runner: Callable[[Any, ProgressCallback], Any],
        *,
        max_workers: int = 2,
        max_pending: int = 16,
        ttl_seconds: float = 3600.0,
        describe_error: Callable[[BaseException], str] | None = None,
    ) -> None:
        self._runner = runner
        self._executor = ThreadPoolExecutor(
            max_workers=max(1, max_workers),
            thread_name_prefix="index-job",
        )
        self._max_pending = max(1, max_pending)
        self._ttl_seconds = max(60.0, ttl_seconds)
        self._describe_error = describe_error or (lambda exception: str(exception))
        self._jobs: dict[str, JobState] = {}
        self._lock = threading.Lock()

    def submit(self, payload: Any) -> JobState:
        with self._lock:
            self._prune_locked()
            active = sum(1 for job in self._jobs.values() if not job.finished)
            if active >= self._max_pending:
                raise JobQueueFullError("视频解析队列已满，请稍后重试")
            job = JobState(job_id="job-" + uuid.uuid4().hex)
            self._jobs[job.job_id] = job
        self._executor.submit(self._run, job.job_id, payload)
        return self.snapshot(job.job_id)  # type: ignore[return-value]

    def snapshot(self, job_id: str) -> JobState | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            return JobState(**job.__dict__)

    def _update(self, job_id: str, **changes: Any) -> None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return
            for key, value in changes.items():
                setattr(job, key, value)
            job.updated_at = time.time()

    def _run(self, job_id: str, payload: Any) -> None:
        self._update(job_id, status=STATUS_RUNNING, stage="PROBE", message="开始解析视频")

        def progress(stage: str, percent: int, message: str) -> None:
            snapshot = self.snapshot(job_id)
            current = snapshot.progress if snapshot else 0
            self._update(
                job_id,
                stage=stage,
                # Progress never moves backwards, even with concurrent stages.
                progress=max(current, max(0, min(int(percent), 99))),
                message=message,
            )

        try:
            result = self._runner(payload, progress)
        except Exception as exception:  # noqa: BLE001 - reported to the caller
            logger.exception("Video index job %s failed", job_id)
            self._update(
                job_id,
                status=STATUS_FAILED,
                stage="FAILED",
                message="视频解析失败",
                error=self._describe_error(exception)[:800],
            )
            return
        self._update(
            job_id,
            status=STATUS_SUCCEEDED,
            stage="DONE",
            progress=100,
            message="解析、切块与向量化完成",
            result=result,
        )

    def _prune_locked(self) -> None:
        deadline = time.time() - self._ttl_seconds
        expired = [
            job_id
            for job_id, job in self._jobs.items()
            if job.finished and job.updated_at < deadline
        ]
        for job_id in expired:
            del self._jobs[job_id]
