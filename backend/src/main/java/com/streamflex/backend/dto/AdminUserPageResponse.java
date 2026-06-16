package com.streamflex.backend.dto;

import java.util.List;

public record AdminUserPageResponse(
    long total,
    int page,
    int pageSize,
    boolean hasMore,
    List<AdminUserView> items
) {
}
