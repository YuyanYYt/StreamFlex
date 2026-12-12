from __future__ import annotations

import base64
import hashlib
import io
import json
import logging
import math
import os
import re
import tempfile
import time
import wave
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextvars import ContextVar, copy_context
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import av
from PIL import Image
from volcenginesdkarkruntime import Ark

from .chunking import (
    CHUNK_SEGMENT,
    PIPELINE_VERSION,
    ChunkDraft,
    TimeWindow,
    assign_to_windows,
    build_chunks,
    clean_keywords,
    format_timestamp,
    plan_windows,
)
from .media_sampling import frame_target_count, frame_targets
from .jobs import JobCancelled, check_cancelled
from .story_media import AgentInputError, allowed_media_roots, local_media_path, open_media
from .models import (
    AudioSummarySegment,
    ChatRequest,
    ChatResponse,
    IndexedChunk,
    IndexVideoRequest,
    IndexVideoResponse,
    RecommendationRequest,
    RecommendationResponse,
    VectorizeRequest,
    VectorizeResponse,
    VideoChapter,
    VideoAnalysisRequest,
    VideoAnalysisResponse,
    VideoHighlight,
)

logger = logging.getLogger(__name__)
ProgressCallback = Callable[[str, int, str], None]
_index_cancelled: ContextVar[Callable[[], bool] | None] = ContextVar("index_cancelled", default=None)


def _no_progress(stage: str, percent: int, message: str) -> None:
    """Default progress sink for synchronous callers."""


class VideoFrameTool:
    """Decode representative frames locally without loading the full video into memory."""

    def __init__(
        self,
        allowed_roots: list[Path],
        min_frames: int,
        max_frames: int,
        sample_interval_seconds: float,
    ) -> None:
        self.allowed_roots = [root.expanduser().resolve() for root in allowed_roots]
        self.min_frames = max(4, min(min_frames, 60))
        self.max_frames = max(self.min_frames, min(max_frames, 240))
        self.sample_interval_seconds = max(
            2.0,
            min(float(sample_interval_seconds), 120.0),
        )

    def resolve_safe_path(self, raw_path: str) -> Path:
        return local_media_path(raw_path, self.allowed_roots)

    def duration(self, path: Path) -> float:
        with open_media(path) as container:
            if not container.streams.video:
                raise AgentInputError("文件中没有可解析的视频画面")
            return self._duration_seconds(container, container.streams.video[0])

    def sample(self, path: Path) -> list[tuple[float, str]]:
        with open_media(path) as container:
            if not container.streams.video:
                raise AgentInputError("文件中没有可解析的视频画面")
            stream = container.streams.video[0]
            duration_seconds = self._duration_seconds(container, stream)
            targets = self._targets(duration_seconds)
            frames: list[tuple[float, str]] = []

            for target in targets:
                check_cancelled(_index_cancelled.get())
                container.seek(
                    int(target * av.time_base),
                    any_frame=False,
                    backward=True,
                )
                selected = None
                for frame in container.decode(video=0):
                    frame_time = float(frame.time) if frame.time is not None else target
                    selected = frame
                    if frame_time >= target:
                        break
                if selected is not None:
                    frames.append((target, self._to_data_url(selected.to_image())))
            return frames

    def _duration_seconds(self, container: av.container.InputContainer, stream: Any) -> float:
        if container.duration:
            return max(1.0, float(container.duration / av.time_base))
        if stream.duration and stream.time_base:
            return max(1.0, float(stream.duration * stream.time_base))
        return 60.0

    def _targets(self, duration_seconds: float) -> list[float]:
        return frame_targets(
            duration_seconds,
            min_frames=self.min_frames,
            max_frames=self.max_frames,
            sample_interval_seconds=self.sample_interval_seconds,
        )

    def target_count(self, duration_seconds: float) -> int:
        return frame_target_count(
            duration_seconds,
            min_frames=self.min_frames,
            max_frames=self.max_frames,
            sample_interval_seconds=self.sample_interval_seconds,
        )

    def _to_data_url(self, image: Image.Image) -> str:
        image.thumbnail((960, 540), Image.Resampling.LANCZOS)
        if image.mode != "RGB":
            image = image.convert("RGB")
        output = io.BytesIO()
        image.save(output, format="JPEG", quality=80, optimize=True)
        encoded = base64.b64encode(output.getvalue()).decode("ascii")
        return f"data:image/jpeg;base64,{encoded}"


@dataclass(frozen=True)
class ExtractedAudioChunk:
    path: Path
    start_seconds: float
    end_seconds: float


class AudioTrackTool:
    """Extract a video's audio track into temporary mono WAV chunks for summarization."""

    sample_rate = 16_000
    sample_width = 2
    channels = 1

    def __init__(self, chunk_seconds: int) -> None:
        self.chunk_seconds = max(60, min(chunk_seconds, 600))

    def has_audio(self, path: Path) -> bool:
        with open_media(path) as container:
            return any(stream.type == "audio" for stream in container.streams)

    def extract_chunks(self, path: Path, output_dir: Path) -> list[ExtractedAudioChunk]:
        chunks: list[ExtractedAudioChunk] = []
        bytes_per_second = self.sample_rate * self.sample_width * self.channels
        target_bytes = self.chunk_seconds * bytes_per_second
        pending = bytearray()
        written_seconds = 0.0

        with open_media(path) as container:
            audio_stream = next(
                (stream for stream in container.streams if stream.type == "audio"),
                None,
            )
            if audio_stream is None:
                return []
            resampler = av.AudioResampler(
                format="s16",
                layout="mono",
                rate=self.sample_rate,
            )
            for frame in container.decode(audio_stream):
                check_cancelled(_index_cancelled.get())
                for resampled in resampler.resample(frame):
                    pending.extend(resampled.to_ndarray().tobytes())
                    while len(pending) >= target_bytes:
                        payload = bytes(pending[:target_bytes])
                        del pending[:target_bytes]
                        chunks.append(
                            self._write_chunk(
                                output_dir,
                                len(chunks),
                                written_seconds,
                                payload,
                                bytes_per_second,
                            )
                        )
                        written_seconds = chunks[-1].end_seconds
            for resampled in resampler.resample(None):
                pending.extend(resampled.to_ndarray().tobytes())

        if pending:
            chunks.append(
                self._write_chunk(
                    output_dir,
                    len(chunks),
                    written_seconds,
                    bytes(pending),
                    bytes_per_second,
                )
            )
        return chunks

    def _write_chunk(
        self,
        output_dir: Path,
        index: int,
        start_seconds: float,
        payload: bytes,
        bytes_per_second: int,
    ) -> ExtractedAudioChunk:
        output_path = output_dir / f"audio-{index:03d}.wav"
        with wave.open(str(output_path), "wb") as output:
            output.setnchannels(self.channels)
            output.setsampwidth(self.sample_width)
            output.setframerate(self.sample_rate)
            output.writeframes(payload)
        end_seconds = start_seconds + len(payload) / bytes_per_second
        return ExtractedAudioChunk(output_path, start_seconds, end_seconds)


class StreamFlexAgent:
    """Agent facade backed by the official Volcengine Ark Python SDK."""

    def __init__(self) -> None:
        api_key = os.environ.get("ARK_API_KEY", "").strip()
        if not api_key:
            raise RuntimeError("ARK_API_KEY 未配置")
        base_model = os.environ.get("ARK_MODEL", "doubao-seed-evolving").strip()
        self.chat_model = os.environ.get("ARK_CHAT_MODEL", base_model).strip()
        self.story_model = os.environ.get("ARK_STORY_MODEL", base_model).strip()
        self.recommendation_model = os.environ.get(
            "ARK_RECOMMENDATION_MODEL",
            base_model,
        ).strip()
        self.video_model = os.environ.get("ARK_VIDEO_MODEL", base_model).strip()
        self.audio_model = os.environ.get(
            "ARK_AUDIO_MODEL",
            "doubao-seed-2.1-lite",
        ).strip()
        self.client = Ark(
            api_key=api_key,
            base_url=os.environ.get(
                "ARK_BASE_URL",
                "https://ark.cn-beijing.volces.com/api/plan/v3",
            ).rstrip("/"),
        )
        self.frame_tool = VideoFrameTool(
            allowed_media_roots(),
            int(os.environ.get("VIDEO_MIN_FRAMES", "8")),
            int(os.environ.get("VIDEO_MAX_FRAMES", "120")),
            float(os.environ.get("VIDEO_SAMPLE_INTERVAL_SECONDS", "15")),
        )
        self.frame_batch_size = max(
            4,
            min(int(os.environ.get("VIDEO_FRAME_BATCH_SIZE", "24")), 32),
        )
        self.audio_tool = AudioTrackTool(
            int(os.environ.get("AUDIO_CHUNK_SECONDS", "300"))
        )
        self.audio_summary_enabled = (
            os.environ.get(
                "AUDIO_SUMMARY_ENABLED",
                os.environ.get("AUDIO_TRANSCRIPTION_ENABLED", "true"),
            ).lower()
            == "true"
        )
        self.max_inline_bytes = int(
            os.environ.get("VIDEO_MAX_INLINE_BYTES", "20971520")
        )
        self.embedding_model = os.environ.get("ARK_EMBEDDING_MODEL", "doubao-embedding-vision-251215").strip()
        self.embedding_dimensions = max(128, int(os.environ.get("EMBEDDING_DIMENSIONS", "512")))
        # Vision embedding models use the multimodal endpoint: one request per
        # chunk, optionally fusing the chunk text with a key frame of its segment.
        multimodal_flag = os.environ.get("ARK_EMBEDDING_MULTIMODAL", "").strip().lower()
        self.embedding_multimodal = (
            multimodal_flag == "true"
            if multimodal_flag
            else "vision" in self.embedding_model.lower()
        )
        self.embedding_keyframes = (
            os.environ.get("EMBEDDING_INCLUDE_KEYFRAMES", "true").lower() == "true"
        )
        self.embedding_batch_size = max(
            1,
            min(int(os.environ.get("EMBEDDING_BATCH_SIZE", "32")), 128),
        )
        self.embedding_concurrency = max(
            1,
            min(int(os.environ.get("EMBEDDING_CONCURRENCY", "4")), 8),
        )
        self.audio_summary_strict = (
            os.environ.get("AUDIO_SUMMARY_STRICT", "true").lower() == "true"
        )
        self.segment_seconds = max(
            15.0,
            min(float(os.environ.get("RAG_SEGMENT_SECONDS", "60")), 600.0),
        )
        self.max_segments = max(1, min(int(os.environ.get("RAG_MAX_SEGMENTS", "48")), 120))
        self.segment_concurrency = max(
            1,
            min(int(os.environ.get("RAG_SEGMENT_CONCURRENCY", "3")), 8),
        )
        self.chunk_max_chars = max(120, int(os.environ.get("RAG_CHUNK_MAX_CHARS", "420")))
        self.chunk_overlap_chars = max(0, int(os.environ.get("RAG_CHUNK_OVERLAP_CHARS", "60")))

    def chat(self, request: ChatRequest) -> ChatResponse:
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": request.system_prompt}
        ]
        messages.extend(message.model_dump() for message in request.messages)
        reply = self._complete(
            messages,
            model=self.chat_model,
            temperature=0.7,
            reasoning_effort="minimal",
        )
        return ChatResponse(reply=reply, model=self.chat_model)

    def analyze_video(self, request: VideoAnalysisRequest) -> VideoAnalysisResponse:
        audio_summaries, audio_track_present = self._summarize_audio(request)
        content, mode, sampled_frames = self._video_content(request)
        audio_summary_context = self._format_audio_summaries(audio_summaries)
        content.append(
            {
                "type": "text",
                "text": (
                    f"影片标题：{request.title}\n已有简介：{request.description}\n"
                    f"临时音轨剧情概要（带绝对时间，若无音轨则为空）：\n{audio_summary_context}\n"
                    "请结合按时间顺序给出的原始画面或分批画面分析，以及临时音轨剧情概要，"
                    "识别主题、主要场景、人物、"
                    "核心观点、题材和内容安全风险。不得只依赖标题。"
                    "临时音轨概要仅用于本次融合，不得作为独立字段输出。"
                    "只能输出 JSON，不要 Markdown。结构："
                    '{"summary":"100字内摘要","plot":"较完整剧情概述",'
                    '"genres":["题材"],"tags":["标签"],"characters":["人物或角色类型"],'
                    '"safety_notes":["风险，没有则空数组"],'
                    '"chapters":[{"start_seconds":0,"end_seconds":60,'
                    '"title":"章节名","summary":"这一段发生的内容"}]}。'
                    "chapters 必须按时间排序并覆盖可识别的主要段落。"
                ),
            }
        )
        reply = self._complete(
            [
                {
                    "role": "system",
                    "content": "你是视频内容理解 Agent。忠于画面证据，不确定时明确保守表达。",
                },
                {"role": "user", "content": content},
            ],
            model=self.video_model,
            temperature=0.1,
            reasoning_effort="low",
        )
        parsed = self._parse_json(reply)
        chapters = self._parse_chapters(parsed.get("chapters"))
        return VideoAnalysisResponse(
            summary=str(parsed.get("summary", "")).strip(),
            plot=str(parsed.get("plot", "")).strip(),
            genres=self._string_list(parsed.get("genres")),
            tags=self._string_list(parsed.get("tags")),
            characters=self._string_list(parsed.get("characters")),
            safety_notes=self._string_list(parsed.get("safety_notes")),
            chapters=chapters,
            audio_summary_segment_count=len(audio_summaries),
            audio_track_present=audio_track_present,
            audio_summary_model=self.audio_model if audio_track_present else "",
            model=self.video_model,
            sampling_mode=mode,
            sampled_frames=sampled_frames,
        )

    def recommend(self, request: RecommendationRequest) -> RecommendationResponse:
        candidates = [candidate.model_dump() for candidate in request.candidates]
        prompt = {
            "current_media": {
                "id": request.current_media_id,
                "title": request.current_title,
            },
            "user_signals": {
                "preferred_genres": request.preferred_genres,
                "preferred_tags": request.preferred_tags,
                "recent_media_ids": request.recent_media_ids,
            },
            "candidates": candidates,
            "limit": request.limit,
        }
        reply = self._complete(
            [
                {
                    "role": "system",
                    "content": (
                        "你是影片推荐 Agent。综合内容相似度、用户偏好、质量与多样性排序。"
                        "只能从候选 id 中选择，不能杜撰。只输出 JSON："
                        '{"media_ids":["id"],"reason":"一句话说明"}'
                    ),
                },
                {"role": "user", "content": json.dumps(prompt, ensure_ascii=False)},
            ],
            model=self.recommendation_model,
            temperature=0.1,
            reasoning_effort="minimal",
        )
        parsed = self._parse_json(reply)
        allowed_ids = {candidate.id for candidate in request.candidates}
        media_ids = [
            item
            for item in self._string_list(parsed.get("media_ids"))
            if item in allowed_ids
        ][: request.limit]
        return RecommendationResponse(
            media_ids=media_ids,
            reason=str(parsed.get("reason", "")).strip(),
            model=self.recommendation_model,
        )

    def vectorize(self, request: VectorizeRequest) -> VectorizeResponse:
        texts = [text.strip() for text in request.texts if text and text.strip()]
        if len(texts) != len(request.texts):
            raise AgentInputError("向量化文本不能为空")
        if request.local_dimensions is not None:
            dimensions = request.local_dimensions
            return VectorizeResponse(
                vectors=[self._local_vector(text, dimensions) for text in texts],
                model=f"local-char-ngram-{dimensions}d-v1",
                dimensions=dimensions,
            )
        vectors, model, dimensions, _ = self._embed(texts)
        return VectorizeResponse(vectors=vectors, model=model, dimensions=dimensions)

    def index_video(
        self,
        request: IndexVideoRequest,
        progress: ProgressCallback | None = None,
    ) -> IndexVideoResponse:
        # The agent is shared across requests. Only workers for this index inherit its cancellation.
        token = _index_cancelled.set(getattr(progress, "cancelled", None))
        try:
            check_cancelled(_index_cancelled.get())
            result = self._index_video(request, progress or _no_progress)
            check_cancelled(_index_cancelled.get())
            return result
        finally:
            _index_cancelled.reset(token)

    def _index_video(self, request: IndexVideoRequest, report: ProgressCallback) -> IndexVideoResponse:
        """Full ingestion: understand per time window, fuse, chunk, embed.

        1. Probe the file and summarize the audio track in temporary chunks.
        2. Split the timeline into windows; describe each window from its frames
           and the overlapping audio gist (multimodal, in parallel).
        3. Fuse the window notes into a summary, plot, chapters and highlights.
        4. Build hierarchical chunks with contextual headers and overlap.
        5. Embed every chunk (text or text + key frame) in batches.
        """

        if request.evidence_version:
            from .dialogue import catalog_material, frame_asset
            source, segments, frames = catalog_material(request)
            report("FUSION", 72, "从已发布的场景和原帧生成影片资料")
            keyframes = {}
            if self.embedding_keyframes and self.embedding_multimodal and frames:
                for segment in segments:
                    check_cancelled(_index_cancelled.get())
                    center = 500 * (segment["start_seconds"] + segment["end_seconds"])
                    _, frame = min(frames, key=lambda item: abs(item[0] - center))
                    keyframes[segment["index"]] = "data:image/jpeg;base64," + base64.b64encode(frame_asset(frame).read_bytes()).decode()
            return self._catalog_result(request, report, source.duration_ms / 1000, segments, [],
                                        source.has_audio, None, keyframes, len(frames), "published-story-scenes")
        if request.video_url.startswith("http://"):
            raise AgentInputError("远程视频地址必须使用 HTTPS")
        if not request.local_path:
            return self._index_remote_video(request, report)

        report("PROBE", 2, "读取视频时长与音轨信息")
        path = self.frame_tool.resolve_safe_path(request.local_path)
        duration = self.frame_tool.duration(path)

        audio_summaries, audio_present = self._summarize_audio_path(
            path,
            lambda done, total: report(
                "AUDIO",
                5 + int(20 * done / max(1, total)),
                f"音轨概要 {done}/{total} 段",
            ),
        )

        report("VISUAL", 26, "按时间抽取代表帧")
        sampled = self.frame_tool.sample(path)
        if not sampled:
            raise RuntimeError("未能从视频中解码出任何画面")
        windows = plan_windows(
            duration,
            target_seconds=self.segment_seconds,
            max_windows=self.max_segments,
        )
        frame_buckets = assign_to_windows(windows, [item[0] for item in sampled])
        segments = self._describe_windows(
            request.title,
            windows,
            [[sampled[index] for index in bucket] for bucket in frame_buckets],
            audio_summaries,
            lambda done, total: report(
                "VISUAL",
                28 + int(42 * done / max(1, total)),
                f"多模态片段理解 {done}/{total}",
            ),
        )
        if not segments:
            raise RuntimeError("视频片段理解未返回任何有效内容")

        report("FUSION", 72, "融合片段笔记，生成摘要、章节与看点")
        inline_video = path.stat().st_size <= self.max_inline_bytes
        return self._catalog_result(request, report, duration, segments, audio_summaries, audio_present,
                                    path if inline_video else None, self._window_keyframes(frame_buckets, sampled),
                                    len(sampled), "segmented-frames+inline-video" if inline_video else "segmented-frames")

    def _catalog_result(self, request, report, duration, segments, audio_summaries, audio_present,
                        inline_path, keyframes, sampled_count, sampling_mode):
        fused = self._fuse_segments(request, inline_path, duration, segments, audio_summaries)
        chapters = self._parse_chapters(fused.get("chapters"))
        highlights = self._parse_highlights(fused.get("highlights"), duration)
        summary = str(fused.get("summary", "")).strip()
        plot = str(fused.get("plot", "")).strip()
        if not summary or not plot:
            raise RuntimeError("模型未返回视频摘要或梗概")
        genres = self._string_list(fused.get("genres"))
        tags = self._string_list(fused.get("tags"))
        characters = self._string_list(fused.get("characters"))
        suggested_title = str(fused.get("suggested_title", "")).strip()[:60]

        report("CHUNKING", 83, "构建分层知识分块")
        drafts = build_chunks(
            video_title=suggested_title or request.title,
            summary=summary,
            plot=plot,
            genres=genres,
            tags=tags,
            characters=characters,
            chapters=[chapter.model_dump() for chapter in chapters],
            segments=segments,
            highlights=[highlight.model_dump() for highlight in highlights],
            duration_seconds=duration,
            max_chars=self.chunk_max_chars,
            overlap=self.chunk_overlap_chars,
        )
        if not drafts:
            raise RuntimeError("未生成任何知识分块")

        images = [
            keyframes.get(draft.window_index)
            if draft.chunk_type == CHUNK_SEGMENT and draft.window_index is not None
            else None
            for draft in drafts
        ]
        report("EMBEDDING", 86, f"向量化 {len(drafts)} 个分块")
        vectors, embedding_model, dimensions, multimodal = self._embed(
            [draft.embedding_text for draft in drafts],
            images,
            lambda done, total: report(
                "EMBEDDING",
                86 + int(12 * done / max(1, total)),
                f"向量化 {done}/{total} 个分块",
            ),
        )
        return IndexVideoResponse(
            suggested_title=suggested_title,
            summary=summary,
            plot=plot,
            genres=genres,
            tags=tags,
            characters=characters,
            safety_notes=self._string_list(fused.get("safety_notes")),
            chapters=chapters,
            highlights=highlights,
            suggested_questions=self._string_list(fused.get("suggested_questions"))[:4],
            chunks=self._indexed_chunks(drafts, vectors),
            duration_seconds=duration,
            segment_count=len(segments),
            audio_summary_segment_count=len(audio_summaries),
            audio_track_present=audio_present,
            audio_summary_model=self.audio_model if audio_summaries else "",
            model=self.video_model,
            sampling_mode=sampling_mode,
            sampled_frames=sampled_count,
            embedding_model=embedding_model,
            embedding_dimensions=dimensions,
            multimodal_embedding=multimodal,
            pipeline_version=PIPELINE_VERSION,
        )

    def _index_remote_video(
        self,
        request: IndexVideoRequest,
        report: ProgressCallback,
    ) -> IndexVideoResponse:
        """HTTPS sources are understood natively; chapters become the fine chunks."""

        report("VISUAL", 20, "方舟原生理解远程视频")
        analysis = self.analyze_video(
            VideoAnalysisRequest(
                media_id=request.knowledge_id,
                title=request.title,
                description=request.description,
                video_url=request.video_url,
                fps=request.fps,
            )
        )
        duration = max((chapter.end_seconds for chapter in analysis.chapters), default=0.0)
        report("CHUNKING", 83, "构建分层知识分块")
        drafts = build_chunks(
            video_title=request.title,
            summary=analysis.summary,
            plot=analysis.plot,
            genres=analysis.genres,
            tags=analysis.tags,
            characters=analysis.characters,
            chapters=[chapter.model_dump() for chapter in analysis.chapters],
            duration_seconds=duration,
            max_chars=self.chunk_max_chars,
            overlap=self.chunk_overlap_chars,
        )
        if not drafts:
            raise RuntimeError("未生成任何知识分块")
        report("EMBEDDING", 86, f"向量化 {len(drafts)} 个分块")
        vectors, embedding_model, dimensions, multimodal = self._embed(
            [draft.embedding_text for draft in drafts]
        )
        return IndexVideoResponse(
            summary=analysis.summary,
            plot=analysis.plot,
            genres=analysis.genres,
            tags=analysis.tags,
            characters=analysis.characters,
            safety_notes=analysis.safety_notes,
            chapters=analysis.chapters,
            chunks=self._indexed_chunks(drafts, vectors),
            duration_seconds=duration,
            model=analysis.model,
            sampling_mode=analysis.sampling_mode,
            embedding_model=embedding_model,
            embedding_dimensions=dimensions,
            multimodal_embedding=multimodal,
            pipeline_version=PIPELINE_VERSION,
        )

    def _describe_windows(
        self,
        title: str,
        windows: list[TimeWindow],
        frames_by_window: list[list[tuple[float, str]]],
        audio_summaries: list[AudioSummarySegment],
        on_progress: Callable[[int, int], None],
    ) -> list[dict[str, Any]]:
        jobs = [
            (window, frames)
            for window, frames in zip(windows, frames_by_window)
            if frames
        ]
        results: dict[int, dict[str, Any]] = {}
        done = 0
        with ThreadPoolExecutor(
            max_workers=min(self.segment_concurrency, max(1, len(jobs))),
            thread_name_prefix="segment",
        ) as pool:
            futures = {
                pool.submit(
                    copy_context().run,
                    self._describe_window,
                    title,
                    window,
                    frames,
                    audio_summaries,
                ): window
                for window, frames in jobs
            }
            for future in as_completed(futures):
                window = futures[future]
                segment = future.result()
                if segment is not None:
                    results[window.index] = segment
                done += 1
                on_progress(done, len(jobs))
        return [results[index] for index in sorted(results)]

    def _describe_window(
        self,
        title: str,
        window: TimeWindow,
        frames: list[tuple[float, str]],
        audio_summaries: list[AudioSummarySegment],
    ) -> dict[str, Any] | None:
        audio_context = "\n".join(
            f"[{format_timestamp(item.start_seconds)}-{format_timestamp(item.end_seconds)}] {item.text}"
            for item in audio_summaries
            if window.overlaps(item.start_seconds, item.end_seconds)
        )
        content = self._frame_content(frames)
        content.append(
            {
                "type": "text",
                "text": (
                    f"视频标题：{title}\n"
                    f"当前片段：{format_timestamp(window.start_seconds)}"
                    f"-{format_timestamp(window.end_seconds)}\n"
                    "覆盖该片段的音轨概要（时间范围可能比片段更宽，仅作参考）：\n"
                    f"{audio_context or '无'}\n"
                    "请只描述这个片段：结合上面按时间排列的画面与音轨概要，说明这一段发生了什么。"
                    "忠于画面证据，不要根据标题猜测，也不要概括整部视频。"
                    "只能输出 JSON，不要 Markdown。结构："
                    '{"title":"16字内片段标题","description":"80到220字的片段内容描述，'
                    '包含场景、人物或物体、动作与变化","on_screen_text":"画面中的字幕、标题或图表文字，'
                    '没有则为空字符串","speech":"这一段声音在讲什么，没有则为空字符串",'
                    '"keywords":["最多8个检索关键词"]}'
                ),
            }
        )
        reply = self._complete_with_retry(
            [
                {
                    "role": "system",
                    "content": "你是视频片段多模态理解 Agent，只陈述当前片段的画面与声音证据。",
                },
                {"role": "user", "content": content},
            ],
            model=self.video_model,
            temperature=0.0,
            reasoning_effort="minimal",
        )
        try:
            parsed = self._parse_json(reply)
        except RuntimeError:
            # A plain-text answer is still usable evidence for this window.
            parsed = {"description": re.sub(r"\s+", " ", reply)[:600]}
        description = str(parsed.get("description", "")).strip()
        if not description:
            return None
        return {
            "index": window.index,
            "start_seconds": window.start_seconds,
            "end_seconds": window.end_seconds,
            "title": str(parsed.get("title", "")).strip()[:40],
            "description": description,
            "on_screen_text": str(parsed.get("on_screen_text", "")).strip()[:300],
            "speech": str(parsed.get("speech", "")).strip()[:300],
            "keywords": clean_keywords(parsed.get("keywords"), limit=8),
        }

    def _fuse_segments(
        self,
        request: IndexVideoRequest,
        inline_path: Path | None,
        duration: float,
        segments: list[dict[str, Any]],
        audio_summaries: list[AudioSummarySegment],
    ) -> dict[str, Any]:
        notes = "\n".join(
            f"[{format_timestamp(segment['start_seconds'])}"
            f"-{format_timestamp(segment['end_seconds'])}"
            f"，{segment['start_seconds']:.0f}-{segment['end_seconds']:.0f}秒] "
            f"{segment['title']}：{segment['description']}"
            + (f" 画面文字：{segment['on_screen_text']}" if segment["on_screen_text"] else "")
            for segment in segments
        )
        content: list[dict[str, Any]] = []
        if inline_path is not None:
            mime = "video/webm" if inline_path.suffix.lower() == ".webm" else "video/mp4"
            encoded = base64.b64encode(inline_path.read_bytes()).decode("ascii")
            content.append(
                {
                    "type": "video_url",
                    "video_url": {
                        "url": f"data:{mime};base64,{encoded}",
                        "fps": request.fps,
                    },
                }
            )
        content.append(
            {
                "type": "text",
                "text": (
                    f"影片标题或文件名：{request.title}\n已有简介：{request.description}\n"
                    f"视频时长：{duration:.0f} 秒\n"
                    f"按时间排列的片段理解笔记：\n{notes}\n"
                    f"临时音轨剧情概要（若无音轨则为空）：\n"
                    f"{self._format_audio_summaries(audio_summaries)}\n"
                    "请综合以上证据（以及原始视频，如已提供）完成整部视频的理解，"
                    "不得只依赖标题，不确定时保守表达。只能输出 JSON，不要 Markdown。结构："
                    '{"suggested_title":"20字内的中文片名建议","summary":"100字内摘要",'
                    '"plot":"较完整的内容或剧情概述","genres":["题材"],"tags":["标签"],'
                    '"characters":["人物或角色类型"],"safety_notes":["风险，没有则空数组"],'
                    '"chapters":[{"start_seconds":0,"end_seconds":60,"title":"章节名",'
                    '"summary":"这一章发生的内容"}],'
                    '"highlights":[{"start_seconds":0,"end_seconds":20,"title":"看点标题",'
                    '"reason":"为什么值得看","poster_candidate":false}],'
                    '"suggested_questions":["观众可能会问的3个问题"]}。'
                    "chapters 必须按时间排序、首尾相接并覆盖全片，相邻且主题相同的片段应合并为一章；"
                    "highlights 最多 5 个，时间必须落在视频时长内。"
                    "请在看点中选择一个适合截取封面的短场景，将它的 poster_candidate 设为 true。"
                    "依据画面描述选择能一眼看出主角、核心场景或主题的镜头，避开字幕卡、转场、结局与剧透。"
                    "其余看点设为 false，没有可靠候选时可以都为 false。"
                ),
            }
        )
        reply = self._complete_with_retry(
            [
                {
                    "role": "system",
                    "content": "你是视频内容理解 Agent。忠于证据，不确定时明确保守表达。",
                },
                {"role": "user", "content": content},
            ],
            model=self.video_model,
            temperature=0.1,
            reasoning_effort="low",
        )
        return self._parse_json(reply)

    def _window_keyframes(
        self,
        frame_buckets: list[list[int]],
        sampled: list[tuple[float, str]],
    ) -> dict[int, str]:
        if not (self.embedding_model and self.embedding_multimodal and self.embedding_keyframes):
            return {}
        return {
            window_index: sampled[bucket[len(bucket) // 2]][1]
            for window_index, bucket in enumerate(frame_buckets)
            if bucket
        }

    def _indexed_chunks(
        self,
        drafts: list[ChunkDraft],
        vectors: list[list[float]],
    ) -> list[IndexedChunk]:
        if len(vectors) != len(drafts):
            raise RuntimeError("向量化结果数量与知识分块不一致")
        return [
            IndexedChunk(
                chunk_type=draft.chunk_type,
                title=draft.title[:200],
                start_seconds=draft.start_seconds,
                end_seconds=draft.end_seconds,
                content=draft.content,
                keywords=draft.keywords,
                vector=vector,
            )
            for draft, vector in zip(drafts, vectors)
        ]

    def _embed(
        self,
        texts: list[str],
        images: list[str | None] | None = None,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> tuple[list[list[float]], str, int, bool]:
        """Embed texts as one consistent set: every vector comes from one model."""

        notify = on_progress or (lambda done, total: None)
        if self.embedding_model:
            try:
                if self.embedding_multimodal:
                    vectors = self._embed_multimodal(texts, images, notify)
                else:
                    vectors = self._embed_text_batches(texts, notify)
                dimensions = len(vectors[0]) if vectors else 0
                if len(vectors) != len(texts) or dimensions == 0 or any(
                    len(vector) != dimensions for vector in vectors
                ):
                    raise RuntimeError("方舟向量化结果数量或维度不一致")
                multimodal = self.embedding_multimodal and any(images or [])
                return vectors, self.embedding_model, dimensions, multimodal
            except JobCancelled:
                raise
            except Exception:
                check_cancelled(_index_cancelled.get())
                if os.environ.get("EMBEDDING_STRICT", "false").lower() == "true":
                    raise
                logger.warning("方舟向量化失败，整批回退到本地向量", exc_info=True)

        vectors = []
        for text in texts:
            check_cancelled(_index_cancelled.get())
            vectors.append(self._local_vector(text))
        notify(len(texts), len(texts))
        return (
            vectors,
            f"local-char-ngram-{self.embedding_dimensions}d-v1",
            self.embedding_dimensions,
            False,
        )

    def _embed_text_batches(
        self,
        texts: list[str],
        notify: Callable[[int, int], None],
    ) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.embedding_batch_size):
            batch = texts[start : start + self.embedding_batch_size]
            response = self._with_retry(
                lambda batch=batch: self.client.embeddings.create(
                    model=self.embedding_model,
                    input=batch,
                    encoding_format="float",
                )
            )
            ordered = sorted(response.data, key=lambda item: getattr(item, "index", 0))
            vectors.extend(self._round_vector(item.embedding) for item in ordered)
            notify(min(len(texts), start + len(batch)), len(texts))
        return vectors

    def _embed_multimodal(
        self,
        texts: list[str],
        images: list[str | None] | None,
        notify: Callable[[int, int], None],
    ) -> list[list[float]]:
        image_list = images if images and len(images) == len(texts) else [None] * len(texts)

        def embed_one(position: int) -> list[float]:
            check_cancelled(_index_cancelled.get())
            parts: list[dict[str, Any]] = [{"type": "text", "text": texts[position]}]
            if image_list[position]:
                parts.append(
                    {"type": "image_url", "image_url": {"url": image_list[position]}}
                )
            response = self._with_retry(
                lambda: self.client.multimodal_embeddings.create(
                    model=self.embedding_model,
                    input=parts,
                    encoding_format="float",
                )
            )
            return self._round_vector(response.data.embedding)

        vectors: list[list[float] | None] = [None] * len(texts)
        done = 0
        with ThreadPoolExecutor(
            max_workers=min(self.embedding_concurrency, max(1, len(texts))),
            thread_name_prefix="embedding",
        ) as pool:
            futures = {pool.submit(copy_context().run, embed_one, index): index for index in range(len(texts))}
            for future in as_completed(futures):
                vectors[futures[future]] = future.result()
                done += 1
                notify(done, len(texts))
        return [vector for vector in vectors if vector is not None]

    def _round_vector(self, values: Any) -> list[float]:
        return [round(float(value), 6) for value in values]

    def _with_retry(self, operation: Callable[[], Any], attempts: int = 3) -> Any:
        """Retry transient model failures; authentication errors fail fast."""

        last_error: Exception | None = None
        for attempt in range(1, max(1, attempts) + 1):
            check_cancelled(_index_cancelled.get())
            try:
                return operation()
            except JobCancelled:
                raise
            except Exception as exception:  # noqa: BLE001 - re-raised below
                check_cancelled(_index_cancelled.get())
                last_error = exception
                message = str(exception)
                if (
                    "AuthenticationError" in type(exception).__name__
                    or "Error code: 401" in message
                    or "Error code: 403" in message
                    or attempt == attempts
                ):
                    break
                time.sleep(min(6.0, 1.2 * attempt))
        assert last_error is not None
        raise last_error

    def _complete_with_retry(
        self,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float,
        reasoning_effort: str,
    ) -> str:
        return self._with_retry(
            lambda: self._complete(
                messages,
                model=model,
                temperature=temperature,
                reasoning_effort=reasoning_effort,
            )
        )

    def _video_content(
        self,
        request: VideoAnalysisRequest,
    ) -> tuple[list[dict[str, Any]], str, int]:
        if request.video_url.startswith("https://"):
            return (
                [
                    {
                        "type": "video_url",
                        "video_url": {"url": request.video_url, "fps": request.fps},
                    }
                ],
                "remote-video",
                0,
            )
        if request.video_url.startswith("http://"):
            raise AgentInputError("远程视频地址必须使用 HTTPS")
        if not request.local_path:
            raise AgentInputError("未提供可分析的本地视频路径")

        path = self.frame_tool.resolve_safe_path(request.local_path)
        if path.stat().st_size <= self.max_inline_bytes:
            mime = "video/webm" if path.suffix.lower() == ".webm" else "video/mp4"
            encoded = base64.b64encode(path.read_bytes()).decode("ascii")
            return (
                [
                    {
                        "type": "video_url",
                        "video_url": {
                            "url": f"data:{mime};base64,{encoded}",
                            "fps": request.fps,
                        },
                    }
                ],
                "inline-video",
                0,
            )

        sampled = self.frame_tool.sample(path)
        if len(sampled) > self.frame_batch_size:
            return (
                self._summarize_sampled_frames(sampled),
                "sampled-frames-batched",
                len(sampled),
            )
        return self._frame_content(sampled), "sampled-frames", len(sampled)

    def _frame_content(
        self,
        sampled: list[tuple[float, str]],
    ) -> list[dict[str, Any]]:
        content: list[dict[str, Any]] = []
        for timestamp, data_url in sampled:
            content.append(
                {
                    "type": "text",
                    "text": f"时间点 {timestamp:.1f} 秒",
                }
            )
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": data_url, "detail": "low"},
                }
            )
        return content

    def _summarize_sampled_frames(
        self,
        sampled: list[tuple[float, str]],
    ) -> list[dict[str, Any]]:
        summaries: list[dict[str, Any]] = []
        for start in range(0, len(sampled), self.frame_batch_size):
            batch = sampled[start : start + self.frame_batch_size]
            batch_content = self._frame_content(batch)
            batch_content.append(
                {
                    "type": "text",
                    "text": (
                        "请按时间顺序分析这一批视频画面。逐段记录可见的主题、场景、人物或产品、"
                        "画面文字、图表数据、动作与明显变化；不要仅根据标题猜测，也不要提前生成"
                        "整部视频的总摘要。输出简洁纯文本，每条保留对应秒数，总长度不超过 "
                        "1600 个中文字符。"
                    ),
                }
            )
            reply = self._complete(
                [
                    {
                        "role": "system",
                        "content": "你是视频分段画面理解 Agent，只陈述画面证据并保留时间点。",
                    },
                    {"role": "user", "content": batch_content},
                ],
                model=self.video_model,
                temperature=0.0,
                reasoning_effort="minimal",
            )
            summaries.append(
                {
                    "type": "text",
                    "text": (
                        f"分批画面分析 [{batch[0][0]:.1f}-{batch[-1][0]:.1f} 秒]：\n"
                        f"{reply}"
                    ),
                }
            )
        return summaries

    def _summarize_audio(
        self,
        request: VideoAnalysisRequest,
    ) -> tuple[list[AudioSummarySegment], bool]:
        if not request.local_path:
            return [], False
        path = self.frame_tool.resolve_safe_path(request.local_path)
        return self._summarize_audio_path(path)

    def _summarize_audio_path(
        self,
        path: Path,
        on_progress: Callable[[int, int], None] | None = None,
    ) -> tuple[list[AudioSummarySegment], bool]:
        audio_present = self.audio_tool.has_audio(path)
        if not audio_present:
            return [], False
        if not self.audio_summary_enabled:
            if self.audio_summary_strict:
                raise RuntimeError("视频包含音轨，但 AUDIO_SUMMARY_ENABLED 未开启")
            return [], True

        summaries: list[AudioSummarySegment] = []
        try:
            with tempfile.TemporaryDirectory(prefix="streamflex-audio-") as temp_dir:
                chunks = self.audio_tool.extract_chunks(path, Path(temp_dir))
                if not chunks:
                    raise RuntimeError("检测到音轨但未能提取音频数据")
                for position, chunk in enumerate(chunks, start=1):
                    check_cancelled(_index_cancelled.get())
                    summaries.extend(self._summarize_audio_chunk(chunk))
                    if on_progress is not None:
                        on_progress(position, len(chunks))
            if not summaries:
                raise RuntimeError("音轨已提取，但模型未返回有效剧情概要")
        except JobCancelled:
            raise
        except Exception:
            check_cancelled(_index_cancelled.get())
            if self.audio_summary_strict:
                raise
            logger.warning("音轨概要失败，降级为仅画面理解", exc_info=True)
            return [], True
        return summaries, True

    def _summarize_audio_chunk(
        self,
        chunk: ExtractedAudioChunk,
    ) -> list[AudioSummarySegment]:
        encoded = base64.b64encode(chunk.path.read_bytes()).decode("ascii")
        reply = self._complete(
            [
                {
                    "role": "system",
                    "content": (
                        "你是视频音轨内容概括 Agent。只根据可辨识语音概括这段在讲什么，"
                        "不猜测听不清的词，不输出逐字稿。"
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "input_audio",
                            "input_audio": {
                                "data": encoded,
                                "format": "wav",
                            },
                        },
                        {
                            "type": "text",
                            "text": (
                                "请用不超过 350 个中文字符概括本段音频讨论的内容，"
                                "保留关键产品、技术名词、测试结论和数字。只输出概要纯文本。"
                            ),
                        },
                    ],
                },
            ],
            model=self.audio_model,
            temperature=0.0,
            reasoning_effort="minimal",
        )
        summary = re.sub(r"^```(?:text)?\s*|\s*```$", "", reply.strip(), flags=re.I)
        if not summary:
            return []
        return [
            AudioSummarySegment(
                start_seconds=chunk.start_seconds,
                end_seconds=chunk.end_seconds,
                text=summary,
            )
        ]

    def _format_audio_summaries(
        self,
        segments: list[AudioSummarySegment],
    ) -> str:
        if not segments:
            return "无"
        return "\n".join(
            f"[{segment.start_seconds:.1f}-{segment.end_seconds:.1f}秒] {segment.text}"
            for segment in segments
        )

    def _complete(
        self,
        messages: list[dict[str, Any]],
        model: str,
        temperature: float,
        reasoning_effort: str,
    ) -> str:
        response = self.client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=temperature,
            reasoning_effort=reasoning_effort,
        )
        content = response.choices[0].message.content
        if not content or not str(content).strip():
            raise RuntimeError("方舟模型返回空内容")
        return str(content).strip()

    def _parse_json(self, raw: str) -> dict[str, Any]:
        cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.I)
        try:
            parsed = json.loads(cleaned)
        except json.JSONDecodeError as exc:
            object_start = cleaned.find("{")
            if object_start < 0:
                raise RuntimeError("模型未返回合法 JSON") from exc
            try:
                parsed, _ = json.JSONDecoder().raw_decode(cleaned[object_start:])
            except json.JSONDecodeError as nested_exc:
                raise RuntimeError("模型未返回合法 JSON") from nested_exc
        if not isinstance(parsed, dict):
            raise RuntimeError("模型 JSON 顶层必须是对象")
        return parsed

    def _string_list(self, value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        return [str(item).strip() for item in value if str(item).strip()]

    def _parse_chapters(self, value: Any) -> list[VideoChapter]:
        if not isinstance(value, list):
            return []
        chapters: list[VideoChapter] = []
        for item in value:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "")).strip()
            summary = str(item.get("summary", "")).strip()
            if not title or not summary:
                continue
            try:
                start = max(0.0, float(item.get("start_seconds", 0)))
                end = max(start, float(item.get("end_seconds", start)))
            except (TypeError, ValueError):
                continue
            chapters.append(
                VideoChapter(
                    start_seconds=start,
                    end_seconds=end,
                    title=title,
                    summary=summary,
                )
            )
        return sorted(chapters, key=lambda chapter: chapter.start_seconds)

    def _parse_highlights(self, value: Any, duration: float) -> list[VideoHighlight]:
        if not isinstance(value, list):
            return []
        highlights: list[VideoHighlight] = []
        for item in value:
            if not isinstance(item, dict):
                continue
            title = str(item.get("title", "")).strip()
            if not title:
                continue
            try:
                start = max(0.0, float(item.get("start_seconds", 0)))
                end = max(start, float(item.get("end_seconds", start)))
            except (TypeError, ValueError):
                continue
            if duration > 0 and start >= duration:
                continue
            highlights.append(
                VideoHighlight(
                    start_seconds=start,
                    end_seconds=min(end, duration) if duration > 0 else end,
                    title=title[:60],
                    reason=str(item.get("reason", "")).strip()[:200],
                    poster_candidate=item.get("poster_candidate") is True,
                )
            )
        highlights.sort(key=lambda highlight: highlight.start_seconds)
        return highlights[:5]

    def _local_vector(self, text: str, dimensions: int | None = None) -> list[float]:
        dimensions = self.embedding_dimensions if dimensions is None else dimensions
        normalized = re.sub(r"\s+", " ", text.lower()).strip()
        compact = normalized.replace(" ", "")
        features: list[str] = []
        features.extend(re.findall(r"[\w]+", normalized, flags=re.UNICODE))
        for width in (1, 2, 3):
            features.extend(compact[index : index + width] for index in range(max(0, len(compact) - width + 1)))

        vector = [0.0] * dimensions
        for feature in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            raw = int.from_bytes(digest, "big", signed=False)
            index = raw % dimensions
            sign = 1.0 if (raw >> 63) == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm > 0:
            vector = [round(value / norm, 7) for value in vector]
        return vector
