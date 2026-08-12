package com.streamflex.backend.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.PositiveOrZero;

public record PaymentWebhookRequest(
    @NotBlank String eventId,
    @NotBlank String orderId,
    @NotBlank String providerTradeNo,
    @NotBlank String status,
    @PositiveOrZero long amountCents,
    long timestamp
) {
}
