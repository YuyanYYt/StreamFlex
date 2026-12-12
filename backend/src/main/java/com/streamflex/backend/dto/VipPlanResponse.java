package com.streamflex.backend.dto;

public record VipPlanResponse(
    String id,
    String name,
    long amountCents,
    String currency,
    int durationDays,
    int availableStock,
    boolean checkoutAvailable
) {
}
