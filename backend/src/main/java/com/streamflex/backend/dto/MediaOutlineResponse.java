package com.streamflex.backend.dto;

import java.util.List;

/** Viewer-facing AI outline of a video, built once at ingestion time. */
public record MediaOutlineResponse(
    String mediaId,
    boolean ready,
    String summary,
    double durationSeconds,
    List<String> tags,
    List<Chapter> chapters,
    List<Highlight> highlights,
    List<String> suggestedQuestions
) {

    public static MediaOutlineResponse unavailable(String mediaId) {
        return new MediaOutlineResponse(mediaId, false, "", 0, List.of(), List.of(), List.of(), List.of());
    }

    public record Chapter(double startSeconds, double endSeconds, String title, String summary) {
    }

    public record Highlight(double startSeconds, double endSeconds, String title, String reason,
                            @com.fasterxml.jackson.annotation.JsonIgnore boolean posterCandidate) {
    }
}
