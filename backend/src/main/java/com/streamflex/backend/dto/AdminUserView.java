package com.streamflex.backend.dto;

public record AdminUserView(
    String id,
    String nickname,
    String email,
    String avatarUrl,
    boolean vipActive,
    String vipExpireAt,
    boolean admin,
    boolean disabled,
    long favoritesCount,
    long historyCount,
    long commentsCount
) {
}
