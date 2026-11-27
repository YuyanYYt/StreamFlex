package com.streamflex.backend.dto;

import java.util.List;

public record MediaDetailResponse(
    MediaSummaryView media,
    String creatorName,
    String creatorFollowers,
    boolean favorited,
    boolean locked,
    long commentsCount,
    List<MediaSummaryView> recommendations,
    long likeCount,
    boolean liked,
    double resumeSeconds,
    String playbackRevision
) {
}
