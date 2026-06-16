package com.streamflex.backend.dto;

public record AdminOverview(
    long mediaCount,
    long publishedMediaCount,
    long movieCount,
    long seriesCount,
    long userCount,
    long vipUserCount,
    long disabledUserCount,
    long commentCount,
    long totalViews,
    long viewsLast7Days,
    double completionRate,
    long totalFavorites,
    long totalHistoryEntries
) {
}
