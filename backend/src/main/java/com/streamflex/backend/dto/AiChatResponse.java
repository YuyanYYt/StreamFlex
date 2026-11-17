package com.streamflex.backend.dto;

import java.util.List;

public record AiChatResponse(
    String reply,
    String model,
    String createdAt,
    List<MediaSummaryView> recommendations,
    List<AiCitation> citations,
    List<String> suggestions
) {

    public AiChatResponse(String reply, String model, String createdAt) {
        this(reply, model, createdAt, List.of(), List.of(), List.of());
    }

    public AiChatResponse(String reply, String model, String createdAt, List<MediaSummaryView> recommendations) {
        this(reply, model, createdAt, recommendations, List.of(), List.of());
    }
}
