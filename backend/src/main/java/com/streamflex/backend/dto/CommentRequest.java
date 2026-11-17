package com.streamflex.backend.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;

public record CommentRequest(
    @NotBlank(message = "评论内容不能为空")
    @Size(max = 400, message = "评论内容不能超过 400 字")
    String content,

    @Size(max = 64, message = "回复目标无效")
    String parentId
) {
}
