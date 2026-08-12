package com.streamflex.backend.dto;

import java.util.List;

public record AiChatResponse(
    String reply,
    String model,
    String createdAt,
    List<MediaSummaryView> recommendations
) {

    public AiChatResponse(String reply, String model, String createdAt) {
        this(reply, model, createdAt, List.of());
    }
}
