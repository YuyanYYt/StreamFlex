package com.streamflex.backend.dto;

public record MediaLikeResponse(String mediaId, boolean liked, long likeCount) {
}
