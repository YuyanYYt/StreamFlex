package com.streamflex.backend.security;

public record AuthenticatedUser(
    String userId,
    String nickname,
    String email
) {
}
