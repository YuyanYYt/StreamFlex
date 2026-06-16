package com.streamflex.backend.dto;

public record HistoryView(
    String mediaId,
    double progressSeconds,
    double durationSeconds,
    double progressPercent,
    String updatedAt,
    MediaSummaryView media
) {
}
