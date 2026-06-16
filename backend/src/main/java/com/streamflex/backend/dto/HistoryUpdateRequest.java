package com.streamflex.backend.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.PositiveOrZero;

public record HistoryUpdateRequest(
    @NotBlank(message = "mediaId 不能为空")
    String mediaId,
    @PositiveOrZero(message = "progressSeconds 不能为负数")
    double progressSeconds,
    @PositiveOrZero(message = "durationSeconds 不能为负数")
    double durationSeconds
) {
}
