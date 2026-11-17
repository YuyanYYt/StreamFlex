"""Pure-Python planning and chunking helpers for the video RAG ingestion pipeline.

Nothing in this module touches the network or native media libraries, so the
segment planner and the chunker can be unit-tested without a model or a video.
"""

from __future__ import annotations

import hashlib
import math
import re
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

PIPELINE_VERSION = "mm-rag-v2"

CHUNK_SUMMARY = "summary"
CHUNK_PLOT = "plot"
CHUNK_CHAPTER = "chapter"
CHUNK_SEGMENT = "segment"
CHUNK_HIGHLIGHT = "highlight"

_CHUNK_LABELS = {
    CHUNK_SUMMARY: "影片摘要",
    CHUNK_PLOT: "完整梗概",
    CHUNK_CHAPTER: "章节",
    CHUNK_SEGMENT: "片段",
    CHUNK_HIGHLIGHT: "看点",
}

_SENTENCE_END = "。！？!?；;…\n"


@dataclass(frozen=True)
class TimeWindow:
    """A contiguous slice of the video that is understood as one unit."""

    index: int
    start_seconds: float
    end_seconds: float

    @property
    def duration(self) -> float:
        return max(0.0, self.end_seconds - self.start_seconds)

    def overlaps(self, start_seconds: float, end_seconds: float) -> bool:
        return start_seconds < self.end_seconds and end_seconds > self.start_seconds


@dataclass
class ChunkDraft:
    """One retrievable unit before it is embedded."""

    chunk_type: str
    title: str
    start_seconds: float
    end_seconds: float
    content: str
    keywords: list[str] = field(default_factory=list)
    embedding_text: str = ""
    window_index: int | None = None


def plan_windows(
    duration_seconds: float,
    *,
    target_seconds: float = 60.0,
    max_windows: int = 48,
) -> list[TimeWindow]:
    """Split the timeline into equally sized windows close to ``target_seconds``.

    Long videos keep at most ``max_windows`` windows, so the window length grows
    instead of the number of model calls.
    """

    duration = max(1.0, float(duration_seconds))
    target = max(10.0, float(target_seconds))
    count = max(1, min(int(max_windows), math.ceil(duration / target)))
    # A short trailing remainder is folded into the previous windows.
    if count > 1 and duration - (count - 1) * target < target * 0.35:
        count -= 1
    size = duration / count
    return [
        TimeWindow(
            index=index,
            start_seconds=round(index * size, 3),
            end_seconds=round(duration if index == count - 1 else (index + 1) * size, 3),
        )
        for index in range(count)
    ]


def assign_to_windows(
    windows: Sequence[TimeWindow],
    timestamps: Sequence[float],
) -> list[list[int]]:
    """Return, for each window, the indexes of the timestamps that fall in it."""

    buckets: list[list[int]] = [[] for _ in windows]
    if not windows:
        return buckets
    for position, timestamp in enumerate(timestamps):
        for window in windows:
            is_last = window.index == len(windows) - 1
            if window.start_seconds <= timestamp < window.end_seconds or (
                is_last and timestamp >= window.start_seconds
            ):
                buckets[window.index].append(position)
                break
    return buckets


def format_timestamp(seconds: float) -> str:
    total = max(0, int(round(float(seconds))))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def split_sentences(text: str) -> list[str]:
    """Split Chinese/English prose into sentences, keeping the punctuation."""

    sentences: list[str] = []
    current: list[str] = []
    for char in text:
        if char == "\n":
            if current:
                sentences.append("".join(current))
                current = []
            continue
        current.append(char)
        if char in _SENTENCE_END:
            sentences.append("".join(current))
            current = []
    if current:
        sentences.append("".join(current))
    return [sentence.strip() for sentence in sentences if sentence.strip()]


def split_text(text: str, *, max_chars: int = 420, overlap: int = 60) -> list[str]:
    """Sentence-aware sliding-window split.

    Sentences are packed up to ``max_chars``. Consecutive chunks share up to
    ``overlap`` trailing characters (whole sentences when possible) so that a fact
    cut at a boundary is still retrievable from either side.
    """

    normalized = re.sub(r"[ \t　]+", " ", (text or "").strip())
    if not normalized:
        return []
    max_chars = max(80, int(max_chars))
    overlap = max(0, min(int(overlap), max_chars // 3))
    if len(normalized) <= max_chars:
        return [normalized]

    units: list[str] = []
    for sentence in split_sentences(normalized):
        if len(sentence) <= max_chars:
            units.append(sentence)
            continue
        # A single run-on sentence is hard-wrapped.
        step = max_chars - overlap
        for start in range(0, len(sentence), step):
            piece = sentence[start : start + max_chars]
            if piece:
                units.append(piece)
            if start + max_chars >= len(sentence):
                break

    chunks: list[str] = []
    current: list[str] = []
    current_length = 0
    for unit in units:
        if current and current_length + len(unit) > max_chars:
            chunks.append("".join(current))
            carried: list[str] = []
            carried_length = 0
            for previous in reversed(current):
                if carried_length + len(previous) > overlap:
                    break
                carried.insert(0, previous)
                carried_length += len(previous)
            if carried_length + len(unit) > max_chars:
                carried, carried_length = [], 0
            current, current_length = carried, carried_length
        current.append(unit)
        current_length += len(unit)
    if current:
        chunks.append("".join(current))
    return chunks


def clean_keywords(values: Any, *, limit: int = 10) -> list[str]:
    if not isinstance(values, (list, tuple)):
        return []
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        keyword = re.sub(r"\s+", " ", str(value)).strip(" #，,。.;；")
        key = keyword.lower()
        if not keyword or len(keyword) > 24 or key in seen:
            continue
        seen.add(key)
        result.append(keyword)
        if len(result) >= limit:
            break
    return result


def _fingerprint(text: str) -> str:
    compact = re.sub(r"[\W_]+", "", text.lower(), flags=re.UNICODE)
    return hashlib.blake2b(compact.encode("utf-8"), digest_size=12).hexdigest()


def embedding_text(video_title: str, chunk: ChunkDraft) -> str:
    """Contextual header + content: what is actually embedded for a chunk.

    Prefixing every chunk with the video title, its level and its time range keeps
    short chunks unambiguous once they are detached from the document.
    """

    label = _CHUNK_LABELS.get(chunk.chunk_type, "内容")
    header = f"《{video_title}》{label}"
    if chunk.end_seconds > chunk.start_seconds:
        header += (
            f"[{format_timestamp(chunk.start_seconds)}"
            f"-{format_timestamp(chunk.end_seconds)}]"
        )
    if chunk.title and chunk.title not in (label, video_title):
        header += f" {chunk.title}"
    lines = [header, chunk.content]
    if chunk.keywords:
        lines.append("关键词：" + "、".join(chunk.keywords))
    return "\n".join(lines)


def _numbered_title(title: str, position: int, total: int) -> str:
    return title if total <= 1 else f"{title}（{position}/{total}）"


def build_chunks(
    *,
    video_title: str,
    summary: str,
    plot: str,
    genres: Iterable[str] = (),
    tags: Iterable[str] = (),
    characters: Iterable[str] = (),
    chapters: Sequence[dict[str, Any]] = (),
    segments: Sequence[dict[str, Any]] = (),
    highlights: Sequence[dict[str, Any]] = (),
    duration_seconds: float = 0.0,
    max_chars: int = 420,
    overlap: int = 60,
) -> list[ChunkDraft]:
    """Turn a video understanding result into a hierarchical list of chunks.

    Levels, from coarse to fine: one summary chunk, the plot split with overlap,
    one chunk per chapter, one or more chunks per time window, and the highlights.
    Near-duplicate chunks are dropped so the index does not repeat itself.
    """

    title = (video_title or "未命名视频").strip()
    duration = max(0.0, float(duration_seconds))
    genre_list = clean_keywords(list(genres), limit=8)
    tag_list = clean_keywords(list(tags), limit=12)
    character_list = clean_keywords(list(characters), limit=10)
    drafts: list[ChunkDraft] = []

    if summary and summary.strip():
        facets = []
        if genre_list:
            facets.append("题材：" + "、".join(genre_list))
        if character_list:
            facets.append("人物：" + "、".join(character_list))
        overview = summary.strip()
        if facets:
            overview += "\n" + "；".join(facets)
        drafts.append(
            ChunkDraft(
                chunk_type=CHUNK_SUMMARY,
                title="影片摘要",
                start_seconds=0.0,
                end_seconds=duration,
                content=overview,
                keywords=clean_keywords(genre_list + tag_list, limit=12),
            )
        )

    plot_parts = split_text(plot or "", max_chars=max_chars, overlap=overlap)
    for position, part in enumerate(plot_parts, start=1):
        drafts.append(
            ChunkDraft(
                chunk_type=CHUNK_PLOT,
                title=_numbered_title("完整梗概", position, len(plot_parts)),
                start_seconds=0.0,
                end_seconds=duration,
                content=part,
            )
        )

    for chapter in chapters:
        chapter_title = str(chapter.get("title", "")).strip()
        chapter_summary = str(chapter.get("summary", "")).strip()
        if not chapter_title or not chapter_summary:
            continue
        start = max(0.0, float(chapter.get("start_seconds", 0.0) or 0.0))
        end = max(start, float(chapter.get("end_seconds", start) or start))
        parts = split_text(chapter_summary, max_chars=max_chars, overlap=overlap)
        for position, part in enumerate(parts, start=1):
            drafts.append(
                ChunkDraft(
                    chunk_type=CHUNK_CHAPTER,
                    title=_numbered_title(chapter_title, position, len(parts)),
                    start_seconds=start,
                    end_seconds=end,
                    content=f"{chapter_title}：{part}",
                )
            )

    for segment in segments:
        description = str(segment.get("description", "")).strip()
        if not description:
            continue
        start = max(0.0, float(segment.get("start_seconds", 0.0) or 0.0))
        end = max(start, float(segment.get("end_seconds", start) or start))
        segment_title = str(segment.get("title", "")).strip() or (
            f"片段 {format_timestamp(start)}-{format_timestamp(end)}"
        )
        body = description
        on_screen_text = str(segment.get("on_screen_text", "")).strip()
        if on_screen_text:
            body += f"\n画面文字：{on_screen_text}"
        speech = str(segment.get("speech", "")).strip()
        if speech:
            body += f"\n声音内容：{speech}"
        keywords = clean_keywords(segment.get("keywords"), limit=8)
        window_index = segment.get("index")
        parts = split_text(body, max_chars=max_chars, overlap=overlap)
        for position, part in enumerate(parts, start=1):
            drafts.append(
                ChunkDraft(
                    chunk_type=CHUNK_SEGMENT,
                    title=_numbered_title(segment_title, position, len(parts)),
                    start_seconds=start,
                    end_seconds=end,
                    content=part,
                    keywords=keywords,
                    window_index=window_index if isinstance(window_index, int) else None,
                )
            )

    for highlight in highlights:
        highlight_title = str(highlight.get("title", "")).strip()
        reason = str(highlight.get("reason", "")).strip()
        if not highlight_title:
            continue
        start = max(0.0, float(highlight.get("start_seconds", 0.0) or 0.0))
        end = max(start, float(highlight.get("end_seconds", start) or start))
        drafts.append(
            ChunkDraft(
                chunk_type=CHUNK_HIGHLIGHT,
                title=highlight_title,
                start_seconds=start,
                end_seconds=end,
                content=f"{highlight_title}：{reason}" if reason else highlight_title,
            )
        )

    unique: list[ChunkDraft] = []
    seen: set[str] = set()
    for draft in drafts:
        fingerprint = _fingerprint(draft.content)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        draft.embedding_text = embedding_text(title, draft)
        unique.append(draft)
    return unique
