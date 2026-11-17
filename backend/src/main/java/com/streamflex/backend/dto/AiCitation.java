package com.streamflex.backend.dto;

/** A time range of the current video that an AI answer was grounded on. */
public record AiCitation(double startSeconds, double endSeconds, String title, double score) {
}
