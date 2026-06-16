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
    CommentStatus status
) {
}
