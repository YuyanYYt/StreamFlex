package com.streamflex.backend.model;

import java.time.Instant;

public record WatchHistoryItem(
    String mediaId,
    double progressSeconds,
    double durationSeconds,
    double progressPercent,
    Instant updatedAt
) {
}
