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
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.web.server.ResponseStatusException;

import static org.junit.jupiter.api.Assertions.assertEquals;

@SpringBootTest
@ActiveProfiles("test")
@DirtiesContext(classMode = DirtiesContext.ClassMode.BEFORE_CLASS)
class PaymentConcurrencyTests {

    @Autowired
    private PaymentService paymentService;

    @Autowired
    private VipPlanRepository planRepository;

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
