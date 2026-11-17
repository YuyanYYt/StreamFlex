package com.streamflex.backend.dto;

import java.util.List;

/** Videos whose analysed content matches a natural-language query, with the best moment. */
public record SemanticSearchResponse(String query, boolean available, List<Item> items) {

    public record Item(
        MediaSummaryView media,
        double score,
        double startSeconds,
        double endSeconds,
        String momentTitle,
        String snippet
    ) {
    }
}
