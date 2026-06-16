package com.streamflex.backend.dto;

public record AuthResponse(
    String token,
    UserView user
) {
}
