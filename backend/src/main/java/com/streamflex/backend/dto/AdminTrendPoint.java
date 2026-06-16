package com.streamflex.backend.dto;

public record AdminTrendPoint(
    String date,
    long views,
    long completions,
    long uniqueViewers
) {
}
