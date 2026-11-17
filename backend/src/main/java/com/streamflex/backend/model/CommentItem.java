package com.streamflex.backend.model;

import java.time.Instant;

public record CommentItem(
    String id,
    String mediaId,
    String userId,
    String nickname,
    String content,
    int likeCount,
    Instant createdAt,
    CommentStatus status,
    String parentId,
    String replyToNickname
) {

    public CommentItem withStatus(CommentStatus nextStatus) {
        return new CommentItem(
            id, mediaId, userId, nickname, content, likeCount, createdAt, nextStatus, parentId, replyToNickname
        );
    }
}
