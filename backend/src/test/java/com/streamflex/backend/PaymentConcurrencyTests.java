package com.streamflex.backend;

import com.streamflex.backend.dto.CreatePaymentOrderRequest;
import com.streamflex.backend.model.VipPlanEntity;
import com.streamflex.backend.repository.VipPlanRepository;
import com.streamflex.backend.service.PaymentService;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.web.server.ResponseStatusException;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

@SpringBootTest
@ActiveProfiles("test")
@DirtiesContext(classMode = DirtiesContext.ClassMode.BEFORE_CLASS)
class PaymentConcurrencyTests {

    @Autowired
    private PaymentService paymentService;

    @Autowired
    private VipPlanRepository planRepository;

    @Autowired
    private org.springframework.jdbc.core.JdbcTemplate jdbc;

    @Test
    void expiredLocalOrderCanBeReplacedAndRepeatedCheckoutGrantsVipOnce() {
        String user = "u-demo";
        String key = "legacy-vip-" + java.time.LocalDate.now(java.time.ZoneOffset.UTC);
        var initial = paymentService.createOrder(user, new CreatePaymentOrderRequest(PaymentService.DEFAULT_PLAN_ID), key);
        jdbc.update("update payment_orders set expires_at = ? where id = ?", java.sql.Timestamp.from(
            java.time.Instant.now().minusSeconds(10)), initial.id());
        var paid = paymentService.purchaseDefaultPlanForLocalUi(user);
        assertEquals("EXPIRED", paymentService.getOrder(user, initial.id()).status());
        assertEquals(paid.getVipExpireAt(), paymentService.purchaseDefaultPlanForLocalUi(user).getVipExpireAt());
        assertEquals(1, jdbc.queryForObject(
            "select count(*) from payment_orders where user_id=? and status='PAID'", Integer.class, user));
    }

    @Test
    void concurrentRetriesOfOneCheckoutReserveOnlyOneUnitAndReplayTheCommittedOrder() throws Exception {
        String user = "u-demo";
        String key = "same-checkout";
        String planId = "shared-retry-plan";
        var request = new CreatePaymentOrderRequest(planId);
        int stock = 10;
        planRepository.save(new VipPlanEntity(planId, "重复下单测试", 100, "CNY", 30, stock, true));

        int callers = 8;
        var executor = Executors.newFixedThreadPool(callers);
        var ready = new CountDownLatch(callers);
        var start = new CountDownLatch(1);
        List<Future<String>> results = new ArrayList<>();
        try {
            for (int index = 0; index < callers; index++) {
                results.add(executor.submit(() -> {
                    ready.countDown();
                    start.await();
                    try {
                        return paymentService.createOrder(user, request, key).id();
                    } catch (ResponseStatusException race) {
                        // A uniqueness conflict rolls back its reservation before the caller retries.
                        assertEquals(409, race.getStatusCode().value());
                        return paymentService.createOrder(user, request, key).id();
                    }
                }));
            }
            assertTrue(ready.await(10, TimeUnit.SECONDS));
            start.countDown();
            String orderId = results.get(0).get(30, TimeUnit.SECONDS);
            for (Future<String> result : results) {
                assertEquals(orderId, result.get(30, TimeUnit.SECONDS));
            }
            assertEquals(orderId, paymentService.createOrder(user, request, key).id());
            assertEquals(planId, paymentService.getOrder(user, orderId).planId());
        } finally {
            executor.shutdownNow();
        }

        assertEquals(1, jdbc.queryForObject(
            "select count(*) from payment_orders where user_id = ? and idempotency_key = ?", Integer.class, user, key));
        assertEquals(stock - 1, planRepository.findById(planId).orElseThrow().getAvailableStock());
    }

    @Test
    void atomicReservationNeverOversellsUnderConcurrency() throws Exception {
        String planId = "limited-concurrency";
        int stock = 5;
        int buyers = 40;
        planRepository.save(new VipPlanEntity(planId, "并发限量方案", 100, "CNY", 30, stock, true));

        ExecutorService executor = Executors.newFixedThreadPool(buyers);
        CountDownLatch ready = new CountDownLatch(buyers);
        CountDownLatch start = new CountDownLatch(1);
        AtomicInteger successfulOrders = new AtomicInteger();
        List<Future<?>> futures = new ArrayList<>();

        try {
            for (int index = 0; index < buyers; index++) {
                String key = "concurrency-" + index;
                futures.add(executor.submit(() -> {
                    ready.countDown();
                    try {
                        start.await();
                        paymentService.createOrder(
                            "u-demo",
                            new CreatePaymentOrderRequest(planId),
                            key
                        );
                        successfulOrders.incrementAndGet();
                    } catch (ResponseStatusException ignored) {
                        // 售罄是预期结果。
                    } catch (InterruptedException exception) {
                        Thread.currentThread().interrupt();
                    }
                }));
            }
            ready.await();
            start.countDown();
            for (Future<?> future : futures) {
                future.get();
            }
        } finally {
            executor.shutdownNow();
        }

        assertEquals(stock, successfulOrders.get());
        assertEquals(0, planRepository.findById(planId).orElseThrow().getAvailableStock());
    }
}
