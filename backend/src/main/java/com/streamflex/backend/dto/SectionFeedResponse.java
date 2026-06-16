package com.streamflex.backend.dto;

import java.util.List;

public record SectionFeedResponse(
    String id,
    String title,
    String description,
    int total,
    int page,
    int pageSize,
    boolean hasMore,
    List<MediaSummaryView> items
) {
}
