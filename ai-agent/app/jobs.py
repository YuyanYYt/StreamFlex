"""Bounded index workers with cooperative cancellation and durable client receipts."""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import threading
import time
import uuid
import zlib
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass, field, replace
from pathlib import Path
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


class JobConflict(RuntimeError):
    pass


class JobCancelled(Exception):
    pass


def check_cancelled(cancelled: Callable[[], bool] | None = None) -> None:
    if cancelled is not None and cancelled():
        raise JobCancelled()


def _fingerprint(payload) -> str:
    # A retry may carry a smaller remaining budget. It cannot renew the original deadline.
    values = payload.model_dump(mode="json", exclude={"timeout_seconds"})
    return hashlib.sha256(json.dumps(values, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


class _Ledger:
    """Reserve a client key before dispatch. Only durable terminal receipts prove completion."""

    def __init__(self, path: Path):
        self.path = path

    def _connect(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        db = sqlite3.connect(self.path, timeout=5)
        db.execute("""CREATE TABLE IF NOT EXISTS index_jobs (
            job_id TEXT PRIMARY KEY, fingerprint TEXT NOT NULL,
            cancel_requested INTEGER NOT NULL DEFAULT 0, receipt BLOB)""")
        return db

    def lookup(self, job_id, fingerprint=None, *, reserve=False, cancel=False):
        tombstone = cancel and re.fullmatch(r"idx-[0-9a-f]{32}-[0-9]+-(story|catalog)", job_id)
        if not reserve and not tombstone and not self.path.exists():
            return None
        with closing(self._connect()) as db, db:
            if reserve:
                inserted = db.execute("INSERT OR IGNORE INTO index_jobs(job_id, fingerprint) VALUES (?, ?)",
                                      (job_id, fingerprint))
                if inserted.rowcount:
                    return None
            if cancel:
                if tombstone:
                    cancelled = JobState(job_id, status=STATUS_FAILED, stage="CANCELLED",
                                         message="解析任务已取消", error="解析任务已取消")
                    db.execute("""INSERT OR IGNORE INTO index_jobs(job_id, fingerprint, cancel_requested, receipt)
                        VALUES (?, '', 1, ?)""", (job_id, self._receipt(cancelled)))
                db.execute("UPDATE index_jobs SET cancel_requested=1 WHERE job_id=? AND receipt IS NULL", (job_id,))
            row = db.execute("SELECT fingerprint, receipt FROM index_jobs WHERE job_id=?", (job_id,)).fetchone()
        if row is None:
            return None
        if fingerprint is not None and row[0] and row[0] != fingerprint:
            raise JobConflict("任务标识已用于不同的解析请求")
        if row[1] is None:
            raise JobConflict("无法确认原解析进程的任务状态，禁止重复派发")
        return JobState(**json.loads(zlib.decompress(row[1])))

    def cancellation_requested(self, job_id):
        with closing(self._connect()) as db:
            row = db.execute("SELECT cancel_requested FROM index_jobs WHERE job_id=?", (job_id,)).fetchone()
        return row is None or bool(row[0])

    @staticmethod
    def _receipt(job: JobState):
        values = vars(job).copy()
        if hasattr(job.result, "model_dump"):
            values["result"] = job.result.model_dump(mode="json")
        return zlib.compress(json.dumps(values, ensure_ascii=False, allow_nan=False).encode(), level=1)

    def finish(self, job: JobState, *, cancelled=None) -> bool:
        receipt = self._receipt(job)
        # Serializing a large catalog may span the deadline. Recheck before persisting success.
        if cancelled and cancelled():
            return False
        with closing(self._connect()) as db, db:
            updated = db.execute("""UPDATE index_jobs SET receipt=?
                WHERE job_id=? AND receipt IS NULL AND (cancel_requested=0 OR ?='CANCELLED')""",
                                 (receipt, job.job_id, job.stage))
            return bool(updated.rowcount)


@dataclass
class _Execution:
    fingerprint: str | None
    deadline: float | None
    stop: threading.Event = field(default_factory=threading.Event)
    future: Future | None = None
    timer: threading.Timer | None = None
    next_poll: float = 0.0
    reason: str = "解析任务已取消"

    def cancelled(self):
        return self.stop.is_set() or (self.deadline is not None and time.monotonic() >= self.deadline)


class IndexJobManager:
    """A running worker owns its slot until its runner and nested workers have exited."""

    def __init__(
        self,
        runner: Callable[[Any, ProgressCallback], Any],
        *,
        max_workers: int = 2,
        max_pending: int = 16,
        ttl_seconds: float = 3600.0,
        describe_error: Callable[[BaseException], str] | None = None,
        ledger_path: Path | None = None,
    ) -> None:
        self._runner = runner
        self._executor = ThreadPoolExecutor(max_workers=max(1, max_workers), thread_name_prefix="index-job")
        self._max_pending = max(1, max_pending)
        self._ttl_seconds = max(60.0, ttl_seconds)
        self._describe_error = describe_error or (lambda exception: str(exception))
        self._jobs: dict[str, JobState] = {}
        self._active: dict[str, _Execution] = {}
        self._ledger = _Ledger(ledger_path) if ledger_path else None
        self._lock = threading.Lock()

    def submit(self, payload: Any) -> JobState:
        client_id = getattr(payload, "client_job_id", None)
        timeout = getattr(payload, "timeout_seconds", None)
        fingerprint = _fingerprint(payload) if client_id else None
        with self._lock:
            self._prune_locked()
            if client_id:
                if self._ledger is None:
                    raise RuntimeError("未配置任务台账")
                existing = self._active.get(client_id)
                if existing:
                    if existing.fingerprint != fingerprint:
                        raise JobConflict("任务标识已用于不同的解析请求")
                    return replace(self._jobs[client_id])
                previous = self._ledger.lookup(client_id, fingerprint)
                if previous:
                    return previous
            if len(self._active) >= self._max_pending:
                raise JobQueueFullError("视频解析队列已满，请稍后重试")
            if client_id:
                previous = self._ledger.lookup(client_id, fingerprint, reserve=True)
                if previous:
                    return previous
            job_id = client_id or "job-" + uuid.uuid4().hex
            job = JobState(job_id)
            control = _Execution(fingerprint, time.monotonic() + timeout if timeout is not None else None)
            self._jobs[job_id] = job
            self._active[job_id] = control
            try:
                control.future = self._executor.submit(self._run, job_id, payload, control)
            except Exception:
                self._finish_locked(job_id, error="解析工作线程不可用")
                raise
            if timeout is not None:
                control.timer = threading.Timer(timeout, self.cancel, args=(job_id,), kwargs={"expired": True})
                control.timer.daemon = True
                control.timer.start()
            return replace(job)

    def snapshot(self, job_id: str) -> JobState | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is not None:
                return replace(job)
            return self._ledger.lookup(job_id) if self._ledger else None

    def cancel(self, job_id: str, *, expired: bool = False) -> JobState | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return self._ledger.lookup(job_id, cancel=True) if self._ledger else None
            if not job.finished:
                control = self._active[job_id]
                if not control.stop.is_set():
                    control.reason = "解析任务已超时" if expired else "解析任务已取消"
                    control.stop.set()
                if control.future.cancel():
                    self._finish_locked(job_id)
                    if job_id not in self._jobs:
                        raise JobConflict("无法确认解析任务的取消回执")
                else:
                    job.status = STATUS_RUNNING
                    job.stage = "CANCELLING"
                    job.message = "正在停止解析，等待工作线程退出"
                    job.updated_at = time.time()
            return replace(self._jobs[job_id])

    def _run(self, job_id, payload, control):
        def cancelled():
            if control.cancelled():
                return True
            now = time.monotonic()
            if control.fingerprint and now >= control.next_poll:
                control.next_poll = now + 0.5
                if self._ledger.cancellation_requested(job_id):
                    control.stop.set()
            return control.cancelled()

        def progress(stage: str, percent: int, message: str):
            check_cancelled(cancelled)
            with self._lock:
                check_cancelled(control.cancelled)
                job = self._jobs[job_id]
                job.status = STATUS_RUNNING
                job.stage = stage
                job.progress = max(job.progress, min(int(percent), 99))
                job.message = message
                job.updated_at = time.time()

        progress.cancelled = cancelled
        result = None
        error = "解析任务意外中断"
        try:
            progress("PROBE", 0, "开始解析视频")
            result = self._runner(payload, progress)
            check_cancelled(cancelled)
            error = None
        except JobCancelled:
            if not control.stop.is_set() and control.cancelled():
                control.reason = "解析任务已超时"
            control.stop.set()
        except Exception as exception:
            logger.exception("Video index job %s failed", job_id)
            error = self._describe_error(exception)[:800] or "视频解析失败"
        finally:
            with self._lock:
                self._finish_locked(job_id, result=result, error=error)

    def _finish_locked(self, job_id, *, result=None, error=None):
        control = self._active.pop(job_id)
        if control.timer:
            control.timer.cancel()
        job = replace(self._jobs[job_id], updated_at=time.time())
        if error is not None:
            job = replace(job, status=STATUS_FAILED, stage="FAILED", message="视频解析失败", error=error)
        else:
            job = replace(job, status=STATUS_SUCCEEDED, stage="DONE", progress=100,
                          message="解析、切块与向量化完成", result=result)
        try:
            cancelled = control.cancelled()
            if not cancelled and control.fingerprint:
                cancelled = not self._ledger.finish(job, cancelled=control.cancelled)
            if cancelled:
                if not control.stop.is_set() and control.cancelled():
                    control.reason = "解析任务已超时"
                job = replace(self._jobs[job_id], updated_at=time.time(), status=STATUS_FAILED, stage="CANCELLED",
                              message=control.reason, error=control.reason, result=None)
                if control.fingerprint and not self._ledger.finish(job):
                    raise JobConflict("无法确认解析任务的取消回执")
        except Exception:
            logger.exception("Could not record terminal state for %s", job_id)
            # A reserved key without a durable receipt remains unknown to every caller.
            del self._jobs[job_id]
            return
        self._jobs[job_id] = job

    def _prune_locked(self):
        deadline = time.time() - self._ttl_seconds
        expired = [key for key, job in self._jobs.items() if job.finished and job.updated_at < deadline]
        for key in expired:
            del self._jobs[key]
