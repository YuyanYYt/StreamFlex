package com.streamflex.backend.dto;

import java.util.List;

public record RankingResponse(
    String updatedAt,
    List<RankingEntry> overall,
    List<RankingEntry> movies,
    List<RankingEntry> series
) {
}
