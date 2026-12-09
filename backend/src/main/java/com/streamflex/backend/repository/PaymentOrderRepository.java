package com.streamflex.backend.repository;

import com.streamflex.backend.model.PaymentOrderEntity;
import com.streamflex.backend.model.PaymentOrderStatus;
import jakarta.persistence.LockModeType;
import java.time.Instant;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface PaymentOrderRepository extends JpaRepository<PaymentOrderEntity, String> {

    Optional<PaymentOrderEntity> findByUserIdAndIdempotencyKey(String userId, String idempotencyKey);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    Optional<PaymentOrderEntity> findFirstByUserIdAndIdempotencyKeyStartingWithOrderByCreatedAtDesc(String userId, String prefix);

    Optional<PaymentOrderEntity> findByIdAndUserId(String id, String userId);

    List<PaymentOrderEntity> findTop100ByStatusAndExpiresAtBefore(PaymentOrderStatus status, Instant expiresAt);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select o from PaymentOrderEntity o where o.id = :orderId")
    Optional<PaymentOrderEntity> findLockedById(@Param("orderId") String orderId);
}
