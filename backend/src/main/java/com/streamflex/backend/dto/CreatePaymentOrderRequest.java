package com.streamflex.backend.dto;

import jakarta.validation.constraints.NotBlank;

public record CreatePaymentOrderRequest(
    @NotBlank(message = "会员方案不能为空")
    String planId
) {
}
