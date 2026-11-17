package com.streamflex.backend.dto;

import java.util.List;

/** Metadata proposed by video understanding, used to pre-fill the publishing form. */
public record AiMetadataSuggestion(
    String title,
    String summary,
    String plot,
    List<String> genres,
    List<String> tags,
    List<String> characters,
    List<String> safetyNotes
) {
}
