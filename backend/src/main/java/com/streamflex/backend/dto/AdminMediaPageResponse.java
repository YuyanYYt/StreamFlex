package com.streamflex.backend.dto;

import java.util.List;

public record AdminMediaPageResponse(
    long total,
    int page,
    int pageSize,
    boolean hasMore,
    List<AdminMediaView> items
) {
}
