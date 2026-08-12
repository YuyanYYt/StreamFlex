from __future__ import annotations

import base64
import hashlib
import io
import json
import math
import os
import re
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import av
from PIL import Image
from volcenginesdkarkruntime import Ark

from .media_sampling import frame_target_count, frame_targets
from .models import (
    AudioSummarySegment,
    ChatRequest,
    ChatResponse,
    RecommendationRequest,
    RecommendationResponse,
    StoryChatRequest,
    StoryChatResponse,
    VectorizeRequest,
    VectorizeResponse,
    VideoChapter,
    VideoAnalysisRequest,
    VideoAnalysisResponse,
)


class VideoFrameTool:
    """Decode representative frames locally without loading the full video into memory."""

    def __init__(
        self,
        allowed_roots: list[Path],
        min_frames: int,
        max_frames: int,
        sample_interval_seconds: float,
    ) -> None:
        self.allowed_roots = [root.resolve() for root in allowed_roots]
        self.min_frames = max(4, min(min_frames, 60))
        self.max_frames = max(self.min_frames, min(max_frames, 240))
        self.sample_interval_seconds = max(
            2.0,
            min(float(sample_interval_seconds), 120.0),
        )

    def resolve_safe_path(self, raw_path: str) -> Path:
        path = Path(raw_path).expanduser().resolve(strict=True)
        if not path.is_file():
            raise ValueError("视频路径不是文件")
        if self.allowed_roots and not any(
            path.is_relative_to(root) for root in self.allowed_roots
        ):
            raise ValueError("视频路径不在允许的媒体目录内")
        return path

    def sample(self, path: Path) -> list[tuple[float, str]]:
        with av.open(str(path)) as container:
            stream = container.streams.video[0]
            duration_seconds = self._duration_seconds(container, stream)
            targets = self._targets(duration_seconds)
            frames: list[tuple[float, str]] = []

            for target in targets:
                container.seek(
                    int(target * av.time_base),
                    any_frame=False,
                    backward=True,
                )
                selected = None
                for frame in container.decode(video=0):
                    frame_time = float(frame.time or target)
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
        with av.open(str(path)) as container:
            return any(stream.type == "audio" for stream in container.streams)

    def extract_chunks(self, path: Path, output_dir: Path) -> list[ExtractedAudioChunk]:
        chunks: list[ExtractedAudioChunk] = []
        bytes_per_second = self.sample_rate * self.sample_width * self.channels
        target_bytes = self.chunk_seconds * bytes_per_second
        pending = bytearray()
        written_seconds = 0.0

        with av.open(str(path)) as container:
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
            "doubao-seed-2-0-lite-260428",
        ).strip()
        self.client = Ark(
            api_key=api_key,
            base_url=os.environ.get(
                "ARK_BASE_URL",
                "https://ark.cn-beijing.volces.com/api/v3",
            ).rstrip("/"),
        )
        project_root = Path(__file__).resolve().parents[2]
        raw_roots = os.environ.get("STREAMFLEX_ALLOWED_MEDIA_ROOTS", "").strip()
        if not raw_roots:
            raw_roots = str(project_root)
        roots = [
            Path(item.strip())
            for item in raw_roots.split(os.pathsep)
            if item.strip()
        ]
        self.frame_tool = VideoFrameTool(
            roots,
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
        self.embedding_model = os.environ.get("ARK_EMBEDDING_MODEL", "").strip()
        self.embedding_dimensions = max(128, int(os.environ.get("EMBEDDING_DIMENSIONS", "512")))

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

    def story_chat(self, request: StoryChatRequest) -> StoryChatResponse:
        messages: list[dict[str, Any]] = [
            {
                "role": "system",
                "content": (
                    request.system_prompt
                    + "\n你是独立的剧情与视频内容解析 AI，不承担影片推荐。"
                    "只依据当前视频的 RAG 证据回答；证据不足时明确说明，不得补写或猜测。"
                ),
            }
        ]
        messages.extend(message.model_dump() for message in request.messages)
        reply = self._complete(
            messages,
            model=self.story_model,
            temperature=0.2,
            reasoning_effort="minimal",
        )
        return StoryChatResponse(reply=reply, model=self.story_model)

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
            raise ValueError("向量化文本不能为空")

        if self.embedding_model:
            try:
                response = self.client.embeddings.create(
                    model=self.embedding_model,
                    input=texts,
                    encoding_format="float",
                )
                vectors = [list(item.embedding) for item in response.data]
                if vectors:
                    return VectorizeResponse(
                        vectors=vectors,
                        model=self.embedding_model,
                        dimensions=len(vectors[0]),
                    )
            except Exception:
                if os.environ.get("EMBEDDING_STRICT", "false").lower() == "true":
                    raise

        vectors = [self._local_vector(text) for text in texts]
        return VectorizeResponse(
            vectors=vectors,
            model=f"local-char-ngram-{self.embedding_dimensions}d-v1",
            dimensions=self.embedding_dimensions,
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
            raise ValueError("远程视频地址必须使用 HTTPS")
        if not request.local_path:
            raise ValueError("未提供可分析的本地视频路径")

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
        audio_present = self.audio_tool.has_audio(path)
        if not audio_present:
            return [], False
        if not self.audio_summary_enabled:
            raise RuntimeError("视频包含音轨，但 AUDIO_SUMMARY_ENABLED 未开启")

        summaries: list[AudioSummarySegment] = []
        with tempfile.TemporaryDirectory(prefix="streamflex-audio-") as temp_dir:
            chunks = self.audio_tool.extract_chunks(path, Path(temp_dir))
            if not chunks:
                raise RuntimeError("检测到音轨但未能提取音频数据")
            for chunk in chunks:
                summaries.extend(self._summarize_audio_chunk(chunk))
        if not summaries:
            raise RuntimeError("音轨已提取，但模型未返回有效剧情概要")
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

    def _local_vector(self, text: str) -> list[float]:
        normalized = re.sub(r"\s+", " ", text.lower()).strip()
        compact = normalized.replace(" ", "")
        features: list[str] = []
        features.extend(re.findall(r"[\w]+", normalized, flags=re.UNICODE))
        for width in (1, 2, 3):
            features.extend(compact[index : index + width] for index in range(max(0, len(compact) - width + 1)))

        vector = [0.0] * self.embedding_dimensions
        for feature in features:
            digest = hashlib.blake2b(feature.encode("utf-8"), digest_size=8).digest()
            raw = int.from_bytes(digest, "big", signed=False)
            index = raw % self.embedding_dimensions
            sign = 1.0 if (raw >> 63) == 0 else -1.0
            vector[index] += sign
        norm = math.sqrt(sum(value * value for value in vector))
        if norm > 0:
            vector = [round(value / norm, 7) for value in vector]
        return vector
