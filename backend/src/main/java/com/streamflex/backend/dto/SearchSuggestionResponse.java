package com.streamflex.backend.dto;

import java.util.List;

public record SearchSuggestionResponse(String query, List<Suggestion> suggestions, List<String> hotKeywords) {

    /** {@code kind} is {@code media} (jump to the video) or {@code keyword} (run a search). */
    public record Suggestion(String kind, String text, String mediaId, String hint) {
    }
}
