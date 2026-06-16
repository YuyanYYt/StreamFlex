package com.streamflex.backend.dto;

public record ProfileOverview(
    int favoriteCount,
    int historyCount,
    int commentCount
) {
}
