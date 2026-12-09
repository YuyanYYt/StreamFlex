"""Production entry point for the single-film causal exploration route."""

from base64 import b64encode
from dataclasses import replace
from functools import lru_cache
import os
from pathlib import Path
import subprocess
import sys
import threading

import psycopg
from psycopg.conninfo import make_conninfo
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from ..story_media import AgentInputError, open_media
from .cloud import Cloud, DEFAULT_PROFILE, file_digest
from .corpus import Corpus, SCHEMA_VERSION
from .explore import investigate
from .ingest import build
from .media import Source

STAGES = frozenset(("asr", "frame", "clip", "scene", "graph", "chapter"))


class IndexNotReady(RuntimeError):
    """The upload workflow has not finished the evidence index for this source."""


INDEX_NOT_READY = "当前影片的剧情证据库尚未就绪，请管理员在上传中心确认建库状态。"


@lru_cache(maxsize=128)
def _describe_file(path, version):
    with open_media(path) as container:
        if not container.streams.video or not container.duration or container.duration < 100000:
            raise AgentInputError("当前文件没有可用于影片回看的有效视频时间轴")
        duration = round(container.duration / 1000)
        has_audio = bool(container.streams.audio)
        video = container.streams.video[0]
        origin_ms = (container.start_time or 0) / 1000
        start_ms = max(0, round((video.start_time or 0) * video.time_base * 1000 - origin_ms))
        if video.duration is not None:
            end_ms = start_ms + round(video.duration * video.time_base * 1000)
        else:
            # Some containers declare only their overall duration, including any audio tail.
            end_ms = max((round((p.pts + (p.duration or 1)) * video.time_base * 1000 - origin_ms)
                          for p in container.demux(video) if p.pts is not None), default=0)
        end_ms = min(duration, end_ms)
        if end_ms <= start_ms:
            raise AgentInputError("原片没有有效的画面时段")
    return Source("", "", path, file_digest(path), duration, has_audio, start_ms, end_ms)


def _source(local_path, title):
    path = Path(local_path).resolve(strict=True)
    stat = path.stat()
    source = _describe_file(path, (stat.st_dev, stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns))
    return replace(source, film=source.sha256, title=title)


def _story_root():
    return Path(os.getenv("STORY_DATA_DIR", "~/.local/share/streamflex/causal-story")).expanduser().resolve()


def _database_settings(root, *, start_local):
    evidence = os.getenv("STORY_EVIDENCE_DSN")
    business = os.getenv("STORY_BUSINESS_DSN")
    if evidence or business:
        if not (evidence and business):
            raise ValueError("请同时配置 STORY_EVIDENCE_DSN 和 STORY_BUSINESS_DSN")
        return evidence, business

    local = dict(host=str(root / "socket"), port=int(os.getenv("STORY_PG_PORT", "55464")), connect_timeout=3)
    evidence = make_conninfo(dbname="streamflex_story_evidence", **local)
    business = make_conninfo(dbname="streamflex_story_business", **local)
    if start_local:
        try:
            with psycopg.connect(evidence):
                pass
        except psycopg.OperationalError:
            starter = Path(__file__).resolve().parents[2] / "scripts" / "start_causal_postgres.py"
            subprocess.run([sys.executable, str(starter)], check=True, timeout=120)
    elif not (root / "postgres" / "PG_VERSION").is_file():
        raise IndexNotReady(INDEX_NOT_READY)
    return evidence, business


def restore_story_database():
    """Restart an existing local cluster when the agent starts."""
    root = _story_root()
    if (root / "postgres" / "PG_VERSION").is_file():
        _database_settings(root, start_local=True)


def _preview_thumbnail(corpus, film, start_ms, end_ms):
    try:
        path = corpus.preview_frame(film, start_ms, end_ms)
        if path is None:
            return None
        with path.open("rb") as frame:
            limit = 96 * 1024
            data = frame.read(limit + 1)
        if len(data) <= limit and data.startswith(b"\xff\xd8\xff"):
            return "data:image/jpeg;base64," + b64encode(data).decode("ascii")
    except OSError:
        pass
    return None


class StoryEngine:
    def __init__(self, *, for_indexing):
        self.root = _story_root()
        evidence_dsn, self.business_dsn = _database_settings(self.root, start_local=for_indexing)
        profile = Path(os.getenv("STORY_QWEN_PROFILE", str(DEFAULT_PROFILE))).expanduser()
        self.cloud = Cloud(self.root, profile)
        self.pool = ConnectionPool(evidence_dsn, kwargs={"row_factory": dict_row}, min_size=1, max_size=16,
                                   open=False, timeout=30)
        try:
            self.pool.open(wait=True)
        except Exception:
            self.pool.close()
            self.cloud.close()
            raise
        self._prepared = False
        self.workers = max(1, min(32, int(os.getenv("STORY_INDEX_WORKERS", "12"))))

    def prepare_index_schema(self):
        if not self._prepared:
            with psycopg.connect(self.business_dsn) as install:
                install.execute("SELECT pg_advisory_xact_lock(hashtext('streamflex:causal:schema'))")
                Corpus(self.pool, self.business_dsn, self.root, self.cloud, {}).initialize()
            self._prepared = True

    def _ready(self, film):
        with psycopg.connect(self.business_dsn) as conn:
            rows = conn.execute("SELECT stage FROM ingest_stage WHERE video_id=%s AND state='completed'", (film,))
            return STAGES.issubset(row[0] for row in rows)

    def _corpus(self, local_path, title):
        source = _source(local_path, title)
        with self.pool.connection() as conn:
            row = conn.execute(
                """SELECT id FROM source_video WHERE source_sha256=%s AND schema_version=%s
                   AND embedding_model=%s AND duration_ms=%s ORDER BY id LIMIT 1""",
                (source.sha256, SCHEMA_VERSION, self.cloud.embed_model, source.duration_ms),
            ).fetchone()
        if row:
            source = replace(source, film=row["id"])
        return Corpus(self.pool, self.business_dsn, self.root, self.cloud, {source.film: source}), source.film

    def index(self, title, local_path, progress):
        corpus, film = self._corpus(local_path, title)
        # Concurrent uploads of identical media share a build. Stored stages can resume after a failure.
        with psycopg.connect(self.business_dsn, autocommit=True) as guard:
            guard.execute("SELECT pg_advisory_lock(hashtextextended(%s,0))", (film,))
            if self._ready(film):
                return
            corpus.register_sources()
            build(corpus, film, self.workers, progress)

    def answer(self, media_id, title, local_path, question, anchor_seconds):
        try:
            corpus, film = self._corpus(local_path, title)
            ready = self._ready(film)
        except psycopg.errors.UndefinedTable as exc:
            raise IndexNotReady(INDEX_NOT_READY) from exc
        if not ready:
            raise IndexNotReady(INDEX_NOT_READY)
        result = investigate(corpus, self.cloud, film, question, anchor_seconds)
        for citation in result["citations"]:
            citation["thumbnail"] = _preview_thumbnail(corpus, film, citation["start_ms"], citation["end_ms"])
            citation["film"] = media_id
        result["model"] = self.cloud.main_model
        return result


_engine = None
_engine_lock = threading.Lock()


def _get_engine(*, for_indexing=False) -> StoryEngine:
    global _engine
    with _engine_lock:
        if _engine is None:
            _engine = StoryEngine(for_indexing=for_indexing)
        if for_indexing:
            _engine.prepare_index_schema()
        return _engine


def index_film(title: str, local_path: str | Path, progress) -> None:
    """Build or resume the evidence index from an administrative upload task."""
    _get_engine(for_indexing=True).index(title, local_path, progress)


def answer_film(media_id: str, title: str, local_path: str | Path, question: str, *, anchor_seconds=None) -> dict:
    """Answer from a ready index whose original bytes and embedding model match."""
    return _get_engine().answer(media_id, title, local_path, question, anchor_seconds)
