package com.streamflex.backend.dto;

import java.util.List;

public record AdminCommentPageResponse(
    long total,
    int page,
    int pageSize,
    boolean hasMore,
    List<AdminCommentView> items
) {
}
