package com.streamflex.backend;

import com.streamflex.backend.model.PaymentOrderEntity;
import com.streamflex.backend.repository.PaymentOrderRepository;
import com.streamflex.backend.repository.VipPlanRepository;
import com.streamflex.backend.security.TokenService;
import com.streamflex.backend.service.PaymentService;
import com.streamflex.backend.service.UserService;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.HexFormat;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest(properties = {
    "spring.datasource.url=jdbc:h2:mem:payment-availability;MODE=PostgreSQL;DB_CLOSE_DELAY=-1;DATABASE_TO_LOWER=TRUE",
    "streamflex.storage.root-path=target/payment-availability-storage",
    "streamflex.payment.provider=mock",
    "streamflex.payment.mock-enabled=false",
    "streamflex.payment.webhook-secret=payment-availability-fixture"
})
@AutoConfigureMockMvc
@ActiveProfiles("test")
class PaymentAvailabilityTests {

    @Autowired private MockMvc mvc;
    @Autowired private PaymentOrderRepository orders;
    @Autowired private VipPlanRepository plans;
    @Autowired private UserService users;
    @Autowired private TokenService tokens;

    private String bearer() {
        return "Bearer " + tokens.generateToken(users.requireUser("u-demo"));
    }

    @Test
    void disabledCheckoutRejectsBothPurchaseRoutesWithoutCreatingOrdersOrReservingStock() throws Exception {
        long count = orders.count();
        var plan = plans.findById(PaymentService.DEFAULT_PLAN_ID).orElseThrow();
        String auth = bearer();
        mvc.perform(get("/api/vip"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.checkoutAvailable").value(false))
            .andExpect(jsonPath("$.ctaLabel").value("支付渠道暂不可用"));
        mvc.perform(get("/api/payments/plans").header(HttpHeaders.AUTHORIZATION, auth))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$[0].checkoutAvailable").value(false));
        mvc.perform(post("/api/payments/orders").header(HttpHeaders.AUTHORIZATION, auth)
                .contentType(MediaType.APPLICATION_JSON).content("{\"planId\":\"pro-year\"}"))
            .andExpect(status().isServiceUnavailable())
            .andExpect(jsonPath("$.message").value("支付渠道暂不可用，暂时无法开通会员"));
        mvc.perform(post("/api/users/me/vip/activate").header(HttpHeaders.AUTHORIZATION, auth))
            .andExpect(status().isServiceUnavailable());
        assertEquals(count, orders.count());
        assertEquals(plan.getAvailableStock(), plans.findById(plan.getId()).orElseThrow().getAvailableStock());
    }

    @Test
    void existingOrdersRemainQueryableAndAcceptSignedCallbacksWhileCheckoutIsDisabled() throws Exception {
        String auth = bearer();
        Instant now = Instant.now();
        orders.saveAndFlush(new PaymentOrderEntity("existing", "u-demo", PaymentService.DEFAULT_PLAN_ID,
            "retry-key", 19900, "CNY", "mock", now, now.plusSeconds(600)));
        long count = orders.count();
        mvc.perform(post("/api/payments/orders").header(HttpHeaders.AUTHORIZATION, auth)
                .header("Idempotency-Key", "retry-key").contentType(MediaType.APPLICATION_JSON)
                .content("{\"planId\":\"pro-year\"}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.id").value("existing"))
            .andExpect(jsonPath("$.checkoutUrl").doesNotExist());
        mvc.perform(post("/api/payments/orders").header(HttpHeaders.AUTHORIZATION, auth)
                .header("Idempotency-Key", "retry-key").contentType(MediaType.APPLICATION_JSON)
                .content("{\"planId\":\"another-plan\"}"))
            .andExpect(status().isConflict());
        mvc.perform(post("/api/payments/orders/existing/mock-pay").header(HttpHeaders.AUTHORIZATION, auth))
            .andExpect(status().isNotFound());

        String payload = """
            {"eventId":"existing-event","orderId":"existing","providerTradeNo":"existing-trade",
             "status":"PAID","amountCents":19900,"timestamp":%d}
            """.formatted(now.getEpochSecond());
        Mac mac = Mac.getInstance("HmacSHA256");
        mac.init(new SecretKeySpec("payment-availability-fixture".getBytes(StandardCharsets.UTF_8), "HmacSHA256"));
        String signature = HexFormat.of().formatHex(mac.doFinal(payload.getBytes(StandardCharsets.UTF_8)));
        mvc.perform(post("/api/payments/webhooks/mock").header("X-Payment-Signature", signature)
                .contentType(MediaType.APPLICATION_JSON).content(payload))
            .andExpect(status().isOk());
        mvc.perform(get("/api/payments/orders/existing").header(HttpHeaders.AUTHORIZATION, auth))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("PAID"));
        assertEquals(count, orders.count());
    }
}
