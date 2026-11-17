package com.streamflex.backend.dto;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record DanmakuRequest(
    @NotBlank(message = "弹幕内容不能为空")
    @Size(max = 60, message = "弹幕不能超过 60 字")
    String content,

    @Min(value = 0, message = "弹幕时间无效")
    @Max(value = 86400, message = "弹幕时间无效")
    double timeSeconds,

    @Size(max = 16, message = "弹幕颜色无效")
    String color
) {
}
