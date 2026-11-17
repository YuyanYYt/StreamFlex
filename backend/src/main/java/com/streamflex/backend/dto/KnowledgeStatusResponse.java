package com.streamflex.backend.dto;

import java.util.Map;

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
    String audioSummaryModel,
    String pipelineVersion,
    double durationSeconds,
    int segmentCount,
    boolean multimodalEmbedding,
    Map<String, Long> chunkTypeCounts,
    String updatedAt
) {
}
