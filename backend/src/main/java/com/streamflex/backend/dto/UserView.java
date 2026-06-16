package com.streamflex.backend.dto;

public record UserView(
    String id,
    String nickname,
    String email,
    String avatarUrl,
    String phone,
    String phoneMasked,
    boolean vipActive,
    String vipExpireAt,
    boolean admin
) {
}
