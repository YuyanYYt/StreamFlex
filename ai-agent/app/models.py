from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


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


class MediaSourceRequest(ApiModel):
    video_url: str = ""
    local_path: str = ""

    @model_validator(mode="after")
    def validate_source(self):
        self.video_url = self.video_url.strip()
        if not self.local_path.strip():
            self.local_path = ""
        if bool(self.video_url) == bool(self.local_path):
            raise ValueError("请提供一个本地视频路径或远程地址")
        return self


class IndexRequest(MediaSourceRequest):
    client_job_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,159}$")
    timeout_seconds: int | None = Field(default=None, ge=1, le=604800)
    source_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    evidence_version: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")

    @model_validator(mode="after")
    def validate_source_version(self):
        if self.client_job_id == "capabilities" or (self.client_job_id or "").startswith("job-"):
            raise ValueError("请使用非保留的解析任务标识")
        if self.source_sha256 and not self.evidence_version:
            raise ValueError("指定片源摘要时必须提供证据版本")
        return self


class StoryIndexRequest(IndexRequest):
    title: str
    force: bool = False

    @model_validator(mode="after")
    def validate_version_pair(self):
        if self.evidence_version and not self.source_sha256:
            raise ValueError("指定剧情证据版本时必须提供片源摘要")
        return self


class StoryChatRequest(StoryIndexRequest):
    run_id: str | None = Field(default=None, pattern=r"^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
    playback_digest: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    media_id: str = Field(min_length=1, max_length=120)
    anchor_seconds: int | None = Field(default=None, ge=0)
    messages: list[ChatMessage] = Field(min_length=1, max_length=12)


class StoryCitation(ApiModel):
    id: str
    start_seconds: float = Field(ge=0)
    end_seconds: float = Field(ge=0)
    title: str
    score: float = 0
    thumbnail: str | None = None


class StoryChatResponse(ChatResponse):
    citations: list[StoryCitation] = Field(default_factory=list)


class VideoAnalysisRequest(MediaSourceRequest):
    media_id: str
    title: str
    description: str = ""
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
    local_dimensions: int | None = Field(default=None, ge=128, le=4096)


class VectorizeResponse(ApiModel):
    vectors: list[list[float]]
    model: str
    dimensions: int


class IndexVideoRequest(IndexRequest):
    # Older callers explicitly send an empty value when no story projection is available.
    evidence_version: str | None = Field(default="", pattern=r"^(?:[0-9a-f]{64})?$")
    knowledge_id: str
    title: str
    description: str = ""
    fps: float = Field(default=0.5, ge=0.2, le=5)


class VideoHighlight(ApiModel):
    start_seconds: float = Field(default=0, ge=0)
    end_seconds: float = Field(default=0, ge=0)
    title: str
    reason: str = ""
    poster_candidate: bool = False


class VideoPosterRequest(MediaSourceRequest):
    source_sha256: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    summary: str = ""
    highlights: list[VideoHighlight] = Field(default_factory=list)
    chapters: list[VideoChapter] = Field(default_factory=list)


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
    source_sha256: str | None = None
    evidence_version: str | None = None


class StoryIndexJobResponse(IndexJobResponse):
    """Story jobs carry only the version receipt, without catalog chunks."""
