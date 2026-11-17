package com.streamflex.backend.dto;

public record CommentResponse(
    String id,
    String mediaId,
    String userId,
    String nickname,
    String content,
    int likeCount,
    boolean ownedByCurrentUser,
    boolean likedByMe,
    String createdAt,
    String parentId,
    String replyToNickname
) {
}
