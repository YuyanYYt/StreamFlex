package com.streamflex.backend.dto;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record RagRecommendationRequest(
    @NotBlank(message = "请描述想看的内容")
    @Size(max = 500, message = "推荐需求不能超过 500 个字符")
    String query,
    @Min(value = 1, message = "推荐数量至少为 1")
    @Max(value = 10, message = "推荐数量最多为 10")
    Integer limit
) {
}
