package com.streamflex.backend.dto;

import java.util.List;

public record RagRecommendationResponse(
    String query,
    String reason,
    String model,
    int evidenceCount,
    List<MediaSummaryView> items
) {
}
