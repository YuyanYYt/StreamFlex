from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


def to_camel(value: str) -> str:
    first, *rest = value.split("_")
    return first + "".join(part.capitalize() for part in rest)


class ApiModel(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)


class ChatMessage(ApiModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=12_000)


class ChatRequest(ApiModel):
    system_prompt: str = Field(min_length=1, max_length=20_000)
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)


class ChatResponse(ApiModel):
    reply: str
    model: str


class StoryChatRequest(ChatRequest):
    pass


class StoryChatResponse(ChatResponse):
    pass


class VideoAnalysisRequest(ApiModel):
    media_id: str
    title: str
    description: str = ""
    video_url: str = ""
    local_path: str = ""
    fps: float = Field(default=0.5, ge=0.2, le=5)


class VideoChapter(ApiModel):
    start_seconds: float = Field(default=0, ge=0)
    end_seconds: float = Field(default=0, ge=0)
    title: str
    summary: str


class AudioSummarySegment(ApiModel):
    start_seconds: float = Field(default=0, ge=0)
    end_seconds: float = Field(default=0, ge=0)
    text: str


class VideoAnalysisResponse(ApiModel):
    summary: str
    plot: str
    genres: list[str]
    tags: list[str]
    characters: list[str]
    safety_notes: list[str]
    chapters: list[VideoChapter]
    audio_summary_segment_count: int
    audio_track_present: bool
    audio_summary_model: str
    model: str
    sampling_mode: str
    sampled_frames: int


class RecommendationCandidate(ApiModel):
    id: str
    title: str
    type: str
    genres: list[str]
    tags: list[str]
    description: str
    rating: float
    rank_score: float


class RecommendationRequest(ApiModel):
    current_media_id: str
    current_title: str
    preferred_genres: list[str] = Field(default_factory=list)
    preferred_tags: list[str] = Field(default_factory=list)
    recent_media_ids: list[str] = Field(default_factory=list)
    candidates: list[RecommendationCandidate] = Field(min_length=1, max_length=40)
    limit: int = Field(default=4, ge=1, le=10)


class RecommendationResponse(ApiModel):
    media_ids: list[str]
    reason: str
    model: str


class VectorizeRequest(ApiModel):
    texts: list[str] = Field(min_length=1, max_length=128)


class VectorizeResponse(ApiModel):
    vectors: list[list[float]]
    model: str
    dimensions: int


class IndexVideoRequest(ApiModel):
    knowledge_id: str
    title: str
    description: str = ""
    video_url: str = ""
    local_path: str = ""
    fps: float = Field(default=0.5, ge=0.2, le=5)


class VideoHighlight(ApiModel):
    start_seconds: float = Field(default=0, ge=0)
    end_seconds: float = Field(default=0, ge=0)
    title: str
    reason: str = ""


class IndexedChunk(ApiModel):
    chunk_type: str
    title: str
    start_seconds: float = Field(default=0, ge=0)
    end_seconds: float = Field(default=0, ge=0)
    content: str
    keywords: list[str] = Field(default_factory=list)
    vector: list[float]


class IndexVideoResponse(ApiModel):
    suggested_title: str = ""
    summary: str
    plot: str
    genres: list[str]
    tags: list[str]
    characters: list[str]
    safety_notes: list[str]
    chapters: list[VideoChapter]
    highlights: list[VideoHighlight] = Field(default_factory=list)
    suggested_questions: list[str] = Field(default_factory=list)
    chunks: list[IndexedChunk]
    duration_seconds: float = 0
    segment_count: int = 0
    audio_summary_segment_count: int = 0
    audio_track_present: bool = False
    audio_summary_model: str = ""
    model: str
    sampling_mode: str
    sampled_frames: int = 0
    embedding_model: str
    embedding_dimensions: int
    multimodal_embedding: bool = False
    pipeline_version: str


class IndexJobResponse(ApiModel):
    job_id: str
    status: str
    stage: str
    progress: int
    message: str = ""
    error: str = ""
    result: IndexVideoResponse | None = None
