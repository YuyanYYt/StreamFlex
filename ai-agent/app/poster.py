"""Select a representative shot using the existing AI outline and the original picture."""
from __future__ import annotations

from io import BytesIO
from itertools import islice
import math
import re

import av
import numpy as np
from PIL import Image

from .models import VideoChapter, VideoHighlight
from .story_media import AgentInputError, open_media, story_source


def _ranked_windows(duration, summary, highlights, chapters):
    """Match the film's main subjects against the AI's timed descriptions."""
    from .causal.corpus import terms

    wanted = set(terms(summary))

    def overlap(value):
        words = set(terms(value))
        return len(wanted & words) / max(1, math.sqrt(len(words)))

    windows = {}
    for model, rows in ((VideoHighlight, highlights), (VideoChapter, chapters)):
        for row in rows or ():
            scene = model.model_validate(row)
            start, end = scene.start_seconds, scene.end_seconds
            if duration > 0:
                end = min(end, duration)
            if not math.isfinite(end) or end <= start:
                continue
            description = scene.reason if isinstance(scene, VideoHighlight) else scene.summary
            text = f"{scene.title} {description}"
            if re.search(r"片尾字幕|片头字幕|演职员表|片尾曲|片头曲|opening credits|end credits", text, re.I):
                continue

            # Weight short scene titles more than long descriptions. A named highlight
            # gives a more precise time range than the chapter that contains it.
            rank = 1.5 * overlap(scene.title) + overlap(description)
            if isinstance(scene, VideoHighlight):
                # The existing fusion call can nominate a representative shot. Older outlines
                # have no nomination and are ranked entirely by subject, timing and picture quality.
                rank += 0.8 + (4.0 if scene.poster_candidate else 0.0)
            if duration > 0:
                position = (start + end) / (2 * duration)
                rank += 1 - abs(position - 0.42) * 2
                if position < 0.06 or position > 0.88:
                    rank -= 1.5
            if re.search(r"大结局|结局|真相大白|揭晓|反转|牺牲|死亡|终局|剧透|片尾|finale|spoiler", text, re.I):
                rank -= 5
            windows[start, end] = max(rank, windows.get((start, end), -math.inf))
    return sorted(windows, key=windows.get, reverse=True)


def _scene_frames(container, stream, start, end):
    """Decode to the target, rejecting keyframes outside the selected story window."""
    origin = (round(container.start_time / av.time_base / stream.time_base)
              if container.start_time is not None else stream.start_time or 0)
    width = end - start
    targets = [start + width * fraction for fraction in (0.24, 0.5, 0.76)]
    tolerance = min(0.5, max(width * 0.05, 1 / float(stream.average_rate or 25)))
    # Short scenes share a single decode pass. Seek again across long chapter gaps.
    groups = [targets] if width <= 6 else [[target] for target in targets]
    for group in groups:
        try:
            container.seek(origin + int(group[0] / stream.time_base), stream=stream)
            for frame in islice(container.decode(stream), 420):
                if frame.pts is None:
                    continue
                seconds = float((frame.pts - origin) * stream.time_base)
                if seconds >= end:
                    break
                if seconds < start or seconds < group[0] - tolerance:
                    continue
                yield frame
                group.pop(0)
                if not group:
                    break
        except av.FFmpegError:
            continue


def _candidates(container, stream, duration):
    # A subsecond clip may have only one keyframe. Decode short clips in one pass.
    if duration <= 10:
        try:
            container.seek(stream.start_time or 0, stream=stream)
        except av.FFmpegError:
            pass
        step = min(40, max(1, round((duration or 5) * float(stream.average_rate or 25) / 12)))
        yield from islice(container.decode(stream), 0, step * 13, step)
        return

    # Seek near each target, accepting a nearby keyframe to keep 4K decoding bounded.
    start = stream.start_time or 0
    sampled = False
    for fraction in (0.42, 0.23, 0.57, 0.15, 0.69, 0.33, 0.78, 0.49, 0.85):
        target = start + int(fraction * duration / stream.time_base)
        try:
            container.seek(target, stream=stream)
            selected = None
            for frame in islice(container.decode(stream), 100):
                selected = frame
                if frame.pts is None or (target - frame.pts) * stream.time_base <= duration * 0.015:
                    break
        except av.FFmpegError:
            continue
        if selected is not None:
            sampled = True
            yield selected
    if not sampled:
        # Some uploads have a valid video stream but lack a seek index.
        yield from islice(container.decode(stream), 0, 240, 20)


def _score(frame: av.VideoFrame) -> float:
    scale = min(1.0, 256 / max(frame.width, frame.height))
    preview = frame.to_image(width=max(1, round(frame.width * scale)), height=max(1, round(frame.height * scale)))
    gray = np.asarray(preview.convert("L"), dtype=np.float32)
    if min(gray.shape) < 4 or np.mean((gray > 12) & (gray < 247)) < 0.06:
        return -1
    # Favor visible, sharp subjects in the center over subtitles or credits.
    h, w = gray.shape
    center = gray[h // 5:h * 4 // 5, w // 5:w * 4 // 5]
    exposure = 1 - abs(float(center.mean()) - 125) / 130
    contrast = min(1.0, float(center.std()) / 52)
    edges = sum(float(np.abs(np.diff(center, axis=axis)).mean()) for axis in (0, 1))
    # Bright silhouettes and neon can look sharp in a tiny thumbnail even when the
    # subject is out of focus. Check how much fine detail survives at a larger scale.
    scale = min(1.0, 640 / max(frame.width, frame.height))
    detail = frame.to_image(width=max(1, round(frame.width * scale)), height=max(1, round(frame.height * scale)))
    luminance = np.asarray(detail.convert("L"), dtype=np.float32)
    h, w = luminance.shape
    crop = luminance[h // 5:4 * h // 5, w // 5:4 * w // 5]
    laplacian = (4 * crop[1:-1, 1:-1] - crop[2:, 1:-1] - crop[:-2, 1:-1]
                 - crop[1:-1, 2:] - crop[1:-1, :-2])
    focus = min(1.0, float(np.mean(np.abs(laplacian) > 20)) / 0.10)
    return exposure + contrast + min(1.0, edges / 22) - 0.95 * (1 - focus)


def _trim_bars(image: Image.Image) -> Image.Image:
    """Only trim matching near-black margins on opposite sides."""
    gray = np.asarray(image.convert("L"))

    def margin(axis: int) -> int:
        content = np.flatnonzero((gray > 18).mean(axis=axis) > 0.02)
        if not content.size:
            return 0
        length = gray.shape[1 - axis]
        first, last = int(content[0]), length - 1 - int(content[-1])
        if abs(first - last) > length * 0.025 or min(first, last) > length * 0.25:
            return 0
        return min(first, last)

    x, y = margin(0), margin(1)
    return image.crop((x, y, image.width - x, image.height - y))


def _encode(frame: av.VideoFrame, aspect: float) -> bytes:
    width, height = frame.width * aspect, frame.height
    scale = min(1.0, 1440 / max(width, height))
    image = frame.to_image(width=max(1, round(width * scale)), height=max(1, round(height * scale)))
    image = _trim_bars(image)
    rotation = getattr(frame, "rotation", 0)
    if rotation:
        image = image.rotate(rotation, expand=True)
    for quality in (89, 76, 60):
        output = BytesIO()
        image.save(output, format="JPEG", quality=quality, optimize=True)
        if output.tell() <= 2 * 1024 * 1024:
            return output.getvalue()
    raise AgentInputError("自动封面超过 2 MB，请手动上传封面")


def generate_poster(local_path: str = "", video_url: str = "", source_sha256: str | None = None,
                    summary: str = "", highlights: list | None = None, chapters: list | None = None) -> bytes:
    """Return JPEG bytes from an allowed local file or a cached remote source."""
    from .causal import IndexNotReady

    try:
        source = story_source(local_path, video_url, indexed_only=True, source_sha256=source_sha256)
    except (OSError, ValueError, IndexNotReady) as exc:
        raise AgentInputError("无法读取视频原片，请检查片源或缓存版本") from exc
    with open_media(source) as container:
        stream = next((s for s in container.streams.video if not s.disposition & av.stream.Disposition.attached_pic), None)
        if stream is None:
            raise AgentInputError("文件中没有可用的视频画面")
        duration = (float(stream.duration * stream.time_base) if stream.duration
                    else (container.duration or 0) / av.time_base)
        windows = _ranked_windows(duration, summary, highlights, chapters)
        best, best_score = None, -1.0
        # Prefer the highest-ranked scene, but compare alternatives if it is dark or soft.
        # Resort to the whole video only when the outline yields no usable picture.
        for window in [*windows[:3], None]:
            if window is None and best is not None:
                break
            candidates = (_scene_frames(container, stream, *window) if window is not None
                          else _candidates(container, stream, duration))
            for frame in candidates:
                score = _score(frame)
                if score > best_score:
                    best, best_score = frame, score
            if best_score >= 2.45:
                break
        if best is None:
            raise AgentInputError("没有找到可用于封面的清晰画面，请手动选择封面")
        return _encode(best, float(stream.sample_aspect_ratio or 1))
