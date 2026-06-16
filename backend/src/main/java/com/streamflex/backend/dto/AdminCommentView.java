package com.streamflex.backend.dto;

public record AdminCommentView(
    String id,
    String mediaId,
    String mediaTitle,
    String mediaType,
    int mediaYear,
    String mediaRegion,
    String mediaQuality,
    String mediaPosterUrl,
    String userId,
    String nickname,
    String content,
    int likeCount,
    String createdAt,
    String status
) {
}
