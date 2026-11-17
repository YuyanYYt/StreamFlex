package com.streamflex.backend.dto;

public record DanmakuView(
    String id,
    String mediaId,
    String nickname,
    String content,
    double timeSeconds,
    String color,
    boolean mine,
    String createdAt
) {
}
