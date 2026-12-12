from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import hmac
import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Callable, TypeVar

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.responses import JSONResponse, Response

load_dotenv(Path(__file__).resolve().parents[1] / ".env.local", override=False)

from .agent import StreamFlexAgent
from .chunking import PIPELINE_VERSION
from .jobs import IndexJobManager, JobConflict, JobQueueFullError, JobState, check_cancelled
from .story_media import AgentInputError
from .poster import generate_poster
from .models import (
    ChatRequest,
    ChatResponse,
    IndexJobResponse,
    IndexVideoRequest,
    RecommendationRequest,
    RecommendationResponse,
    StoryChatRequest,
    StoryChatResponse,
    StoryCitation,
    StoryIndexRequest,
    StoryIndexJobResponse,
    VideoAnalysisRequest,
    VideoAnalysisResponse,
    VideoPosterRequest,
    VectorizeRequest,
    VectorizeResponse,
)

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        from .causal import restore_story_database

        await asyncio.to_thread(restore_story_database)
    except Exception:
        logger.exception("Failed to restart the existing story evidence database")
    yield


app = FastAPI(title="StreamFlex AI Agent", version="1.1.0", lifespan=lifespan)
ResponseT = TypeVar("ResponseT")
request_limit = max(1, int(os.environ.get("AI_MAX_CONCURRENT_REQUESTS", "8")))
request_slots = asyncio.Semaphore(request_limit)
chat_limit = int(os.environ.get("AI_MAX_CONCURRENT_CHATS", max(1, request_limit // 2)))
chat_slots = asyncio.Semaphore(max(1, min(chat_limit, request_limit - 1)))


@lru_cache(maxsize=1)
def get_agent() -> StreamFlexAgent:
    return StreamFlexAgent()


def describe_agent_error(exception: BaseException) -> str:
    """Map an internal failure to a message that is safe to show an admin."""

    message = str(exception)
    if (
        "AuthenticationError" in type(exception).__name__
        or "AuthenticationError" in message
        or "Error code: 401" in message
    ):
        return "方舟 API Key 无效、已失效或已被撤销"
    if isinstance(exception, (ValueError, RuntimeError, FileNotFoundError)) and message:
        # Raised by the pipeline itself with a user-facing explanation.
        return message
    return f"方舟模型调用失败（{type(exception).__name__}），请检查 Agent 日志"


@app.exception_handler(JobConflict)
async def job_conflict(_request, exception: JobConflict):
    return JSONResponse(status_code=409, content={"detail": str(exception)})


def job_ledger(name: str) -> Path:
    root = Path(os.getenv("STORY_DATA_DIR", "~/.local/share/streamflex/causal-story")).expanduser()
    return root / "index-jobs" / (name + ".sqlite3")


def build_catalog_index(request: IndexVideoRequest, progress) -> dict:
    result = get_agent().index_video(request, progress)
    # catalog_material verifies both the source hash and the exact database version before projection.
    return {"result": result.model_dump(mode="json"), "source_sha256": request.source_sha256,
            "evidence_version": request.evidence_version or None}


@lru_cache(maxsize=1)
def get_index_jobs() -> IndexJobManager:
    return IndexJobManager(
        build_catalog_index,
        max_workers=int(os.environ.get("INDEX_MAX_CONCURRENT_JOBS", "2")),
        max_pending=int(os.environ.get("INDEX_MAX_PENDING_JOBS", "16")),
        describe_error=describe_agent_error,
        ledger_path=job_ledger("catalog"),
    )


def build_story_index(request: StoryIndexRequest, progress) -> dict:
    from .dialogue import index_film
    from .story_media import story_source

    progress("STORY_SOURCE", 1, "读取影片原片")
    cancelled = getattr(progress, "cancelled", None)
    candidate = request.client_job_id is not None
    try:
        source = story_source(request.local_path, request.video_url, candidate=candidate, cancelled=cancelled)
    except (OSError, ValueError) as exception:
        raise ValueError("无法读取剧情证据库的影片原片，请检查媒体源") from exception
    check_cancelled(cancelled)
    return index_film(request.title, source, progress, force=request.force, candidate=candidate,
                      source_sha256=request.source_sha256, evidence_version=request.evidence_version,
                      cancelled=cancelled)


@lru_cache(maxsize=1)
def get_story_index_jobs() -> IndexJobManager:
    return IndexJobManager(
        build_story_index,
        ledger_path=job_ledger("story"),
        max_workers=int(os.environ.get("INDEX_MAX_CONCURRENT_JOBS", "2")),
        max_pending=int(os.environ.get("INDEX_MAX_PENDING_JOBS", "16")),
        describe_error=lambda exception: (
            "剧情证据库未完成，请检查影片和模型服务后重试"
        ),
    )


def to_job_response(job: JobState) -> IndexJobResponse:
    return IndexJobResponse(
        job_id=job.job_id,
        status=job.status,
        stage=job.stage,
        progress=job.progress,
        message=job.message,
        error=job.error,
        **(job.result or {}),
    )


def verify_internal_token(
    x_agent_token: str | None = Header(default=None),
) -> None:
    expected = os.environ.get("AGENT_INTERNAL_TOKEN", "").strip()
    if not expected:
        raise HTTPException(status_code=503, detail="内部 Agent 令牌未配置")
    if x_agent_token is None or not hmac.compare_digest(x_agent_token.encode(), expected.encode()):
        raise HTTPException(status_code=401, detail="内部 Agent 令牌无效")


async def run_agent_call(
    operation: Callable[[], ResponseT], *, chat: bool = False,
) -> ResponseT:
    if chat:
        if chat_slots.locked():
            raise HTTPException(status_code=429, detail="AI 对话繁忙，请稍后重试")
        await chat_slots.acquire()
    try:
        await request_slots.acquire()
    except asyncio.CancelledError:
        if chat:
            chat_slots.release()
        raise

    def release_slots(completed):
        request_slots.release()
        if chat:
            chat_slots.release()
        if not completed.cancelled():
            completed.exception()  # Retrieve a worker error even if the client has disconnected.

    # Cancelling a request does not stop a synchronous provider call in its worker thread.
    worker = asyncio.create_task(asyncio.to_thread(operation))
    worker.add_done_callback(release_slots)
    try:
        return await asyncio.shield(worker)
    except HTTPException:
        raise
    except AgentInputError as exception:
        raise HTTPException(status_code=422, detail=str(exception)) from exception
    except Exception as exception:
        logger.exception("AI Agent operation failed")
        message = str(exception)
        if "AuthenticationError" in message or "Error code: 401" in message:
            detail = "方舟 API Key 无效、已失效或已被撤销"
        else:
            detail = "方舟模型调用失败，请检查 Agent 日志"
        raise HTTPException(status_code=502, detail=detail) from exception


@app.get("/health")
def health() -> dict[str, str | bool]:
    return {
        "status": "UP",
        "configured": bool(os.environ.get("ARK_API_KEY", "").strip()),
        "model": os.environ.get("ARK_MODEL", "doubao-seed-evolving"),
        "pipeline": PIPELINE_VERSION,
    }


@app.post(
    "/v1/chat",
    response_model=ChatResponse,
    dependencies=[Depends(verify_internal_token)],
)
async def chat(request: ChatRequest) -> ChatResponse:
    return await run_agent_call(lambda: get_agent().chat(request), chat=True)


@app.post(
    "/v1/story-chat",
    response_model=StoryChatResponse,
    dependencies=[Depends(verify_internal_token)],
)
async def story_chat(request: StoryChatRequest) -> StoryChatResponse:
    # Story chat has its own provider. Its availability is independent of the Ark agent.
    return await run_agent_call(lambda: answer_current_film(request), chat=True)


def answer_current_film(request: StoryChatRequest) -> StoryChatResponse:
    from .dialogue import IndexNotReady, InvalidTimecode, answer_film
    from .story_media import story_source

    if request.messages[-1].role != "user":
        raise HTTPException(status_code=422, detail="最后一条消息必须是当前影片的问题")
    question = request.messages[-1].content
    if len(request.messages) > 1:
        context = "\n".join(f"{msg.role}: {msg.content[:600]}" for msg in request.messages[-5:-1])
        question = f"对话上文（仅用于理解指代，事实需要回看原片核对）\n{context}\n本轮观众问题：{question}"
    def resolve_source():
        return story_source(request.local_path, request.video_url, indexed_only=True,
                            playback_digest=request.playback_digest, source_sha256=request.source_sha256,
                            revalidate=not (request.playback_digest or request.source_sha256))

    try:
        source = resolve_source()
    except IndexNotReady as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except (OSError, ValueError) as exc:
        raise HTTPException(status_code=422, detail="无法读取当前影片原片，请检查媒体源") from exc
    try:
        result = answer_film(request.media_id, request.title, source, question,
                             anchor_seconds=request.anchor_seconds, latest_question=request.messages[-1].content,
                             run_id=request.run_id, source_sha256=request.source_sha256,
                             evidence_version=request.evidence_version)
        if request.video_url and source != resolve_source():
            raise IndexNotReady("回答期间片源发生变化，请刷新影片后再问。")
        citations = [
            StoryCitation(
                id=item["id"], title=item["title"], thumbnail=item["thumbnail"],
                start_seconds=item["start_ms"] / 1000, end_seconds=item["end_ms"] / 1000,
            )
            for item in result["citations"] if item["film"] == request.media_id
        ]
        return StoryChatResponse(reply=result["answer"], model=result["model"], citations=citations)
    except IndexNotReady as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except AgentInputError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except InvalidTimecode as exc:
        return StoryChatResponse(reply=str(exc), model="local", citations=[])
    except Exception as exc:
        logger.error("Causal story request failed for media=%s (%s)", request.media_id, type(exc).__name__)
        raise HTTPException(status_code=502, detail="剧情 AI 未能完成原片核对，请检查影片索引及模型服务") from exc


@app.post(
    "/v1/story-index-jobs",
    response_model=StoryIndexJobResponse,
    status_code=202,
    dependencies=[Depends(verify_internal_token)],
)
def submit_story_index_job(request: StoryIndexRequest) -> StoryIndexJobResponse:
    try:
        job = get_story_index_jobs().submit(request)
        return story_job_response(job)
    except JobQueueFullError as exception:
        raise HTTPException(status_code=429, detail=str(exception)) from exception


@app.get(
    "/v1/story-index-jobs/{job_id}",
    response_model=StoryIndexJobResponse,
    dependencies=[Depends(verify_internal_token)],
)
def get_story_index_job(job_id: str) -> StoryIndexJobResponse:
    return story_job_response(get_story_index_jobs().snapshot(job_id))


@app.post("/v1/story-index-jobs/{job_id}/cancel", response_model=StoryIndexJobResponse,
          dependencies=[Depends(verify_internal_token)])
def cancel_story_index_job(job_id: str) -> StoryIndexJobResponse:
    return story_job_response(get_story_index_jobs().cancel(job_id))


def story_job_response(job: JobState | None) -> StoryIndexJobResponse:
    if job is None:
        raise HTTPException(status_code=404, detail="剧情证据建库任务不存在或已过期")
    return StoryIndexJobResponse(job_id=job.job_id, status=job.status, stage=job.stage,
                                 progress=job.progress, message=job.message, error=job.error, **(job.result or {}))


@app.post("/video/poster", dependencies=[Depends(verify_internal_token)], response_class=Response,
          responses={200: {"content": {"image/jpeg": {}}}})
async def video_poster(request: VideoPosterRequest) -> Response:
    jpeg = await run_agent_call(lambda: generate_poster(**request.model_dump()))
    return Response(content=jpeg, media_type="image/jpeg")


@app.post(
    "/v1/analyze-video",
    response_model=VideoAnalysisResponse,
    dependencies=[Depends(verify_internal_token)],
)
async def analyze_video(request: VideoAnalysisRequest) -> VideoAnalysisResponse:
    return await run_agent_call(lambda: get_agent().analyze_video(request))


@app.post(
    "/v1/recommend",
    response_model=RecommendationResponse,
    dependencies=[Depends(verify_internal_token)],
)
async def recommend(request: RecommendationRequest) -> RecommendationResponse:
    return await run_agent_call(lambda: get_agent().recommend(request))


@app.post(
    "/v1/vectorize",
    response_model=VectorizeResponse,
    dependencies=[Depends(verify_internal_token)],
)
async def vectorize(request: VectorizeRequest) -> VectorizeResponse:
    return await run_agent_call(lambda: get_agent().vectorize(request))


@app.post(
    "/v1/index-jobs",
    response_model=IndexJobResponse,
    dependencies=[Depends(verify_internal_token)],
)
def submit_index_job(request: IndexVideoRequest) -> IndexJobResponse:
    """Queue understanding + chunking + embedding of one video."""

    if not request.client_job_id:
        try:
            get_agent()  # Preserve the original synchronous configuration check for legacy callers.
        except RuntimeError as exception:
            raise HTTPException(status_code=503, detail=str(exception)) from exception
    try:
        return to_job_response(get_index_jobs().submit(request))
    except JobQueueFullError as exception:
        raise HTTPException(status_code=429, detail=str(exception)) from exception


@app.get("/v1/index-jobs/capabilities", dependencies=[Depends(verify_internal_token)])
def index_capabilities():
    return {"candidatePublication": True, "cancellation": True}


@app.get(
    "/v1/index-jobs/{job_id}",
    response_model=IndexJobResponse,
    dependencies=[Depends(verify_internal_token)],
)
def get_index_job(job_id: str) -> IndexJobResponse:
    job = get_index_jobs().snapshot(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="视频解析任务不存在或已过期")
    return to_job_response(job)


@app.post("/v1/index-jobs/{job_id}/cancel", response_model=IndexJobResponse,
          dependencies=[Depends(verify_internal_token)])
def cancel_index_job(job_id: str) -> IndexJobResponse:
    job = get_index_jobs().cancel(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="视频解析任务不存在或已过期")
    return to_job_response(job)
