package com.streamflex.backend.dto;

import com.fasterxml.jackson.annotation.JsonInclude;

/** A time range of the current video that an AI answer was grounded on. */
public record AiCitation(
    double startSeconds, double endSeconds, String title, double score,
    @JsonInclude(JsonInclude.Include.NON_NULL) String id,
    @JsonInclude(JsonInclude.Include.NON_NULL) String thumbnail
) {
    public AiCitation(double startSeconds, double endSeconds, String title, double score) {
        this(startSeconds, endSeconds, title, score, null, null);
    }
}
