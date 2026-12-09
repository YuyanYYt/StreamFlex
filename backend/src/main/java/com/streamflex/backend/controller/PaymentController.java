package com.streamflex.backend.controller;

import com.streamflex.backend.dto.ActionResponse;
import com.streamflex.backend.dto.CreatePaymentOrderRequest;
import com.streamflex.backend.dto.PaymentOrderResponse;
import com.streamflex.backend.dto.VipPlanResponse;
import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.service.PaymentService;
import jakarta.validation.Valid;
import java.util.List;
import org.springframework.http.HttpHeaders;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/payments")
public class PaymentController {

    private final PaymentService paymentService;

    public PaymentController(PaymentService paymentService) {
        this.paymentService = paymentService;
    }

    @GetMapping("/plans")
    public List<VipPlanResponse> listPlans() {
        return paymentService.listPlans();
    }

    @PostMapping("/orders")
    public PaymentOrderResponse createOrder(
        @Valid @RequestBody CreatePaymentOrderRequest request,
        @RequestHeader(value = "Idempotency-Key", required = false) String idempotencyKey,
        Authentication authentication
    ) {
        return paymentService.createOrder(currentUserId(authentication), request, idempotencyKey);
    }

    @GetMapping("/orders/{orderId}")
    public PaymentOrderResponse getOrder(@PathVariable String orderId, Authentication authentication) {
        return paymentService.getOrder(currentUserId(authentication), orderId);
    }

    @PostMapping("/orders/{orderId}/mock-pay")
    public PaymentOrderResponse mockPay(@PathVariable String orderId, Authentication authentication) {
        return paymentService.mockPay(currentUserId(authentication), orderId);
    }

    @PostMapping("/webhooks/{provider}")
    public ActionResponse webhook(
        @PathVariable String provider,
        @RequestHeader(value = "X-Payment-Signature", required = false) String signature,
        @RequestBody String rawPayload
    ) {
        paymentService.processWebhook(provider, rawPayload, signature);
        return new ActionResponse("ok");
    }

    private String currentUserId(Authentication authentication) {
        return ((AuthenticatedUser) authentication.getPrincipal()).userId();
    }
}
