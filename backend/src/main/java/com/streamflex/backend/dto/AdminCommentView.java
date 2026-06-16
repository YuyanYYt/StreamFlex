package com.streamflex.backend.dto;

public record AdminCommentView(
    String id,
    String mediaId,
    String mediaTitle,
    String userId,
    String nickname,
    String content,
    int likeCount,
    String createdAt,
    String status
) {
}
