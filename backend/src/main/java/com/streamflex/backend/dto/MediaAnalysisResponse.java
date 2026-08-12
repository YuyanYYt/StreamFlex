package com.streamflex.backend.dto;

import java.util.List;

public record MediaAnalysisResponse(
    String mediaId,
    String status,
    String summary,
    String plot,
    List<String> genres,
    List<String> tags,
    List<String> characters,
    List<String> safetyNotes,
    String model,
    String samplingMode,
    int sampledFrames,
    String errorMessage,
    String updatedAt
) {
}
