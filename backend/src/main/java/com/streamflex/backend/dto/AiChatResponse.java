package com.streamflex.backend.dto;

public record AiChatResponse(
    String reply,
    String model,
    String createdAt
) {
}
