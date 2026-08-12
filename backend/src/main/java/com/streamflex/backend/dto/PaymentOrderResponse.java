package com.streamflex.backend.dto;

public record PaymentOrderResponse(
    String id,
    String planId,
    long amountCents,
    String currency,
    String status,
    String provider,
    String checkoutUrl,
    String createdAt,
    String expiresAt,
    String paidAt
) {
}
