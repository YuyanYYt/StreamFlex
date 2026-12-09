package com.streamflex.backend.dto;

import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.PositiveOrZero;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotEmpty;
import jakarta.validation.constraints.Size;
import java.util.List;

public record AiChatRequest(
    @NotEmpty(message = "请至少发送一条消息")
    @Size(max = 20, message = "单次对话最多携带 20 条消息")
    List<@Valid AiChatMessageRequest> messages,

    @Size(max = 120, message = "媒体标识过长")
    String mediaId,
    @Pattern(regexp="[0-9a-f]{64}") String playbackDigest,
    @PositiveOrZero Integer anchorSeconds,
    @Pattern(regexp="[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}") String traceId
) {
}
