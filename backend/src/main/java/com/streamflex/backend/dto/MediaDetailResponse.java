package com.streamflex.backend.dto;

import java.util.List;

public record MediaDetailResponse(
    MediaSummaryView media,
    String creatorName,
    String creatorFollowers,
    boolean favorited,
    boolean locked,
    long commentsCount,
    List<MediaSummaryView> recommendations
) {
}
