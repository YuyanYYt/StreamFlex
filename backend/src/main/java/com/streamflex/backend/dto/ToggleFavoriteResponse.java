package com.streamflex.backend.dto;

public record ToggleFavoriteResponse(
    boolean favorited,
    String mediaId
) {
}
