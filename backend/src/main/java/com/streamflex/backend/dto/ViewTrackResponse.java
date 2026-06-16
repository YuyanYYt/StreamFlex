package com.streamflex.backend.dto;

public record ViewTrackResponse(
    String mediaId,
    long viewCount
) {
}
