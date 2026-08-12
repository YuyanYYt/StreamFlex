package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;

@Entity
@Table(name = "payment_events")
public class PaymentEventEntity {

    @Id
    @Column(length = 100)
    private String eventId;

    @Column(length = 40, nullable = false)
    private String orderId;

    @Column(nullable = false, updatable = false)
    private Instant receivedAt;

    protected PaymentEventEntity() {
    }

    public PaymentEventEntity(String eventId, String orderId, Instant receivedAt) {
        this.eventId = eventId;
        this.orderId = orderId;
        this.receivedAt = receivedAt;
    }
}
