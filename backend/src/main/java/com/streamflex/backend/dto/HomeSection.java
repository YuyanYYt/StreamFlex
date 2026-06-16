package com.streamflex.backend.dto;

import java.util.List;

public record HomeSection(
    String id,
    String title,
    String description,
    List<MediaSummaryView> items
) {
}
