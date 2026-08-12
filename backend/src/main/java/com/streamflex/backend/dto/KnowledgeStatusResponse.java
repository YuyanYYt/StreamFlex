package com.streamflex.backend.dto;

public record KnowledgeStatusResponse(
    String mediaId,
    String knowledgeId,
    boolean ready,
    String summary,
    String plot,
    long chunkCount,
    String analysisModel,
    String embeddingModel,
    int embeddingDimensions,
    int sampledFrames,
    boolean audioTrackPresent,
    int audioSummarySegmentCount,
    String audioSummaryModel
) {
}
