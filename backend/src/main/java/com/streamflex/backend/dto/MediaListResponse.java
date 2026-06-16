package com.streamflex.backend.dto;

import java.util.List;

public record MediaListResponse(
    int total,
    int page,
    int pageSize,
    boolean hasMore,
    List<MediaSummaryView> items,
    List<String> availableGenres,
    List<Integer> availableYears,
    List<String> availableRegions
) {
}
