package com.streamflex.backend.dto;

public record UploadResponse(
    String url,
    String filename,
    String contentType,
    long size
) {
}
