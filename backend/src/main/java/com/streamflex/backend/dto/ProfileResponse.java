package com.streamflex.backend.dto;

import java.util.List;

public record ProfileResponse(
    UserView user,
    ProfileOverview overview,
    List<HistoryView> continueWatching,
    List<MediaSummaryView> favorites
) {
}
