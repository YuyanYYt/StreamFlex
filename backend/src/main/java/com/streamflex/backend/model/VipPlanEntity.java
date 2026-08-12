package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.Version;

@Entity
@Table(name = "vip_plans")
public class VipPlanEntity {

    @Id
    @Column(length = 40)
    private String id;

    @Column(length = 80, nullable = false)
    private String name;

    @Column(nullable = false)
    private long amountCents;

    @Column(length = 8, nullable = false)
    private String currency;

    @Column(nullable = false)
    private int durationDays;

    @Column(nullable = false)
    private int availableStock;

    @Column(nullable = false)
    private boolean active;

    @Version
    private long version;

    protected VipPlanEntity() {
    }

    public VipPlanEntity(
        String id,
        String name,
        long amountCents,
        String currency,
        int durationDays,
        int availableStock,
        boolean active
    ) {
        this.id = id;
        this.name = name;
        this.amountCents = amountCents;
        this.currency = currency;
        this.durationDays = durationDays;
        this.availableStock = availableStock;
        this.active = active;
    }

    public String getId() {
        return id;
    }

    public String getName() {
        return name;
    }

    public long getAmountCents() {
        return amountCents;
    }

    public String getCurrency() {
        return currency;
    }

    public int getDurationDays() {
        return durationDays;
    }

    public int getAvailableStock() {
        return availableStock;
    }

    public boolean isActive() {
        return active;
    }
}
