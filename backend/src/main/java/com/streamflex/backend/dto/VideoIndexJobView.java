package com.streamflex.backend.dto;

/** Progress of an asynchronous video index job; {@code upload} is set once READY. */
public record VideoIndexJobView(
    String jobId,
    String status,
    String stage,
    int progress,
    String message,
    String error,
    String mediaId,
    String url,
    String filename,
    long size,
    boolean reused,
    UploadResponse upload,
    String createdAt,
    String updatedAt
) {
}
