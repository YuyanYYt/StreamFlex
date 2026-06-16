package com.streamflex.backend.dto;

import java.util.List;

public record AdminMediaAnalyticsResponse(
    String mediaId,
    String title,
    String status,
    long totalViews,
    long runtimeViews,
    long completionCount,
    double completionRate,
    long commentsCount,
    long favoritesCount,
    String lastViewedAt,
    List<AdminTrendPoint> trend7d,
    List<AdminTrendPoint> trend30d
) {
}
