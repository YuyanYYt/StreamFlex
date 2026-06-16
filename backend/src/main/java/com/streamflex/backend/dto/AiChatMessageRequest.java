package com.streamflex.backend.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record AiChatMessageRequest(
    @NotBlank(message = "消息角色不能为空")
    @Size(max = 20, message = "消息角色不合法")
    String role,

    @NotBlank(message = "消息内容不能为空")
    @Size(max = 4000, message = "单条消息不能超过 4000 个字符")
    String content
) {
}
