from __future__ import annotations

import math


def frame_target_count(
    duration_seconds: float,
    *,
    min_frames: int,
    max_frames: int,
    sample_interval_seconds: float,
) -> int:
    """Return a bounded frame count without importing native media libraries."""

    duration = max(1.0, float(duration_seconds))
    interval_count = math.ceil(duration / sample_interval_seconds) + 1
    return min(max_frames, max(min_frames, interval_count))


def frame_targets(
    duration_seconds: float,
    *,
    min_frames: int,
    max_frames: int,
    sample_interval_seconds: float,
) -> list[float]:
    """Spread frame timestamps across the full media duration."""

    duration = max(1.0, float(duration_seconds))
    count = frame_target_count(
        duration,
        min_frames=min_frames,
        max_frames=max_frames,
        sample_interval_seconds=sample_interval_seconds,
    )
    if count == 1:
        return [0.0]
    edge = max(0.0, duration - 0.2)
    return [edge * index / (count - 1) for index in range(count)]
