from __future__ import annotations

import asyncio
import hmac
import logging
import os
from functools import lru_cache
from pathlib import Path
from typing import Callable, TypeVar

from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException

load_dotenv(Path(__file__).resolve().parents[1] / ".env.local", override=False)

from .agent import StreamFlexAgent
from .models import (
    ChatRequest,
    ChatResponse,
    RecommendationRequest,
    RecommendationResponse,
    StoryChatRequest,
    StoryChatResponse,
    VideoAnalysisRequest,
    VideoAnalysisResponse,
    VectorizeRequest,
    VectorizeResponse,
)

app = FastAPI(title="StreamFlex AI Agent", version="1.0.0")
logger = logging.getLogger(__name__)
ResponseT = TypeVar("ResponseT")
request_slots = asyncio.Semaphore(
    max(1, int(os.environ.get("AI_MAX_CONCURRENT_REQUESTS", "8")))
)


@lru_cache(maxsize=1)
def get_agent() -> StreamFlexAgent:
    return StreamFlexAgent()


def verify_internal_token(
    x_agent_token: str | None = Header(default=None),
) -> None:
    expected = os.environ.get("AGENT_INTERNAL_TOKEN", "").strip()
    if expected and (
        x_agent_token is None or not hmac.compare_digest(x_agent_token, expected)
    ):
        raise HTTPException(status_code=401, detail="内部 Agent 令牌无效")


async def run_agent_call(
    operation: Callable[[], ResponseT],
) -> ResponseT:
    async with request_slots:
        try:
            return await asyncio.to_thread(operation)
        except HTTPException:
            raise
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
    }


@app.post(
    "/v1/chat",
    response_model=ChatResponse,
    dependencies=[Depends(verify_internal_token)],
)
async def chat(request: ChatRequest) -> ChatResponse:
    return await run_agent_call(lambda: get_agent().chat(request))


@app.post(
    "/v1/story-chat",
    response_model=StoryChatResponse,
    dependencies=[Depends(verify_internal_token)],
)
async def story_chat(request: StoryChatRequest) -> StoryChatResponse:
    return await run_agent_call(lambda: get_agent().story_chat(request))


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
