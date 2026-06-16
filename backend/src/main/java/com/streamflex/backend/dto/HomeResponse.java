package com.streamflex.backend.dto;

import java.util.List;

public record HomeResponse(
    MediaSummaryView hero,
    String heroBadge,
    List<HomeSection> sections
) {
}
