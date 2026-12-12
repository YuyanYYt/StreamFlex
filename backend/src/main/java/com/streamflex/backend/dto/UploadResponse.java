package com.streamflex.backend.dto;

public record UploadResponse(
    String url,
    String filename,
    String contentType,
    long size,
    boolean ready,
    String knowledgeId,
    String analysisSummary,
    Integer ragChunkCount,
    String embeddingModel,
    Integer embeddingDimensions,
    Integer sampledFrames,
    Boolean audioTrackPresent,
    Integer audioSummarySegmentCount,
    String audioSummaryModel,
    Integer segmentCount,
    Double durationSeconds,
    Boolean reused,
    AiMetadataSuggestion suggestion,
    String posterUrl
) {

    public static UploadResponse storedOnly(String url, String filename, String contentType, long size) {
        return new UploadResponse(
            url, filename, contentType, size, false,
            null, null, null, null, null, null, null, null, null, null, null, null, null, null
        );
    }
}
