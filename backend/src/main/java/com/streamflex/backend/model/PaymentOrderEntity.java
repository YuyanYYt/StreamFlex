package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;
import jakarta.persistence.Version;
import java.time.Instant;

@Entity
@Table(
    name = "payment_orders",
    uniqueConstraints = {
        @UniqueConstraint(
            name = "uk_payment_order_user_idempotency",
            columnNames = {"user_id", "idempotency_key"}
        ),
        @UniqueConstraint(name = "uk_payment_order_provider_trade", columnNames = "provider_trade_no")
    }
)
public class PaymentOrderEntity {

    @Id
    @Column(length = 40)
    private String id;

    @Column(name = "user_id", length = 32, nullable = false)
    private String userId;

    @Column(name = "plan_id", length = 40, nullable = false)
    private String planId;

    @Column(name = "idempotency_key", length = 100, nullable = false)
    private String idempotencyKey;

    @Column(nullable = false)
    private long amountCents;

    @Column(length = 8, nullable = false)
    private String currency;

    @Enumerated(EnumType.STRING)
    @Column(length = 20, nullable = false)
    private PaymentOrderStatus status;

    @Column(length = 32, nullable = false)
    private String provider;

    @Column(name = "provider_trade_no", length = 100)
    private String providerTradeNo;

    @Column(nullable = false, updatable = false)
    private Instant createdAt;

    @Column(nullable = false)
    private Instant expiresAt;

    private Instant paidAt;

    @Version
    private long version;

    protected PaymentOrderEntity() {
    }

    public PaymentOrderEntity(
        String id,
        String userId,
        String planId,
        String idempotencyKey,
        long amountCents,
        String currency,
        String provider,
        Instant createdAt,
        Instant expiresAt
    ) {
        this.id = id;
        this.userId = userId;
        this.planId = planId;
        this.idempotencyKey = idempotencyKey;
        this.amountCents = amountCents;
        this.currency = currency;
        this.provider = provider;
        this.status = PaymentOrderStatus.PENDING;
        this.createdAt = createdAt;
        this.expiresAt = expiresAt;
    }

    public void markPaid(String tradeNo, Instant paidAt) {
        this.status = PaymentOrderStatus.PAID;
        this.providerTradeNo = tradeNo;
        this.paidAt = paidAt;
    }

    public void markCancelled(PaymentOrderStatus terminalStatus) {
        if (terminalStatus != PaymentOrderStatus.CANCELLED && terminalStatus != PaymentOrderStatus.EXPIRED) {
            throw new IllegalArgumentException("订单只能取消或过期");
        }
        this.status = terminalStatus;
    }

    public String getId() {
        return id;
    }

    public String getUserId() {
        return userId;
    }

    public String getPlanId() {
        return planId;
    }

    public long getAmountCents() {
        return amountCents;
    }

    public String getCurrency() {
        return currency;
    }

    public PaymentOrderStatus getStatus() {
        return status;
    }

    public String getProvider() {
        return provider;
    }

    public String getProviderTradeNo() {
        return providerTradeNo;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public Instant getExpiresAt() {
        return expiresAt;
    }

    public Instant getPaidAt() {
        return paidAt;
    }
}
