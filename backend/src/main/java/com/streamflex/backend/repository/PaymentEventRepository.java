package com.streamflex.backend.repository;

import com.streamflex.backend.model.PaymentEventEntity;
import org.springframework.data.jpa.repository.JpaRepository;

public interface PaymentEventRepository extends JpaRepository<PaymentEventEntity, String> {
}
