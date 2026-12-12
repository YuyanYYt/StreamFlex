package com.streamflex.backend.service;

import org.springframework.dao.DataAccessException;
import org.springframework.transaction.PlatformTransactionManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.config.PaymentProperties;
import com.streamflex.backend.dto.CreatePaymentOrderRequest;
import com.streamflex.backend.dto.PaymentOrderResponse;
import com.streamflex.backend.dto.PaymentWebhookRequest;
import com.streamflex.backend.dto.VipPlanResponse;
import com.streamflex.backend.model.PaymentEventEntity;
import com.streamflex.backend.model.PaymentOrderEntity;
import com.streamflex.backend.model.PaymentOrderStatus;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.model.VipPlanEntity;
import com.streamflex.backend.repository.PaymentEventRepository;
import com.streamflex.backend.repository.PaymentOrderRepository;
import com.streamflex.backend.repository.VipPlanRepository;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Duration;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.HexFormat;
import java.util.List;
import java.util.Locale;
import java.util.UUID;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;

@Service
public class PaymentService {

    public static final String DEFAULT_PLAN_ID = "pro-year";
    private static final String MOCK_PROVIDER = "mock";

    private final VipPlanRepository planRepository;
    private final PaymentOrderRepository orderRepository;
    private final PaymentEventRepository eventRepository;
    private final PaymentProperties paymentProperties;
    private final UserService userService;
    private final ObjectMapper objectMapper;
    private final TransactionTemplate expirationTransaction;
    private static final Logger log = LoggerFactory.getLogger(PaymentService.class);

    public PaymentService(
        VipPlanRepository planRepository,
        PaymentOrderRepository orderRepository,
        PaymentEventRepository eventRepository,
        PaymentProperties paymentProperties,
        UserService userService,
        ObjectMapper objectMapper,
        PlatformTransactionManager transactions
    ) {
        this.planRepository = planRepository;
        this.orderRepository = orderRepository;
        this.eventRepository = eventRepository;
        this.paymentProperties = paymentProperties;
        this.userService = userService;
        this.objectMapper = objectMapper;
        this.expirationTransaction = new TransactionTemplate(transactions);
        initializeDefaultPlan();
    }

    @Transactional(readOnly = true)
    public List<VipPlanResponse> listPlans() {
        return planRepository.findByActiveTrueOrderByAmountCentsAsc().stream()
            .map(this::toPlanResponse)
            .toList();
    }

    public boolean isCheckoutAvailable() {
        return paymentProperties.isMockEnabled() && MOCK_PROVIDER.equals(paymentProperties.getProvider());
    }

    private void requireCheckoutAvailable() {
        if (!isCheckoutAvailable()) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "支付渠道暂不可用，暂时无法开通会员");
        }
    }

    @Transactional
    public PaymentOrderResponse createOrder(
        String userId,
        CreatePaymentOrderRequest request,
        String idempotencyKey
    ) {
        userService.requireUser(userId);
        String normalizedKey = normalizeIdempotencyKey(idempotencyKey);
        PaymentOrderEntity existing = orderRepository
            .findByUserIdAndIdempotencyKey(userId, normalizedKey)
            .orElse(null);
        if (existing != null) {
            if (!existing.getPlanId().equals(request.planId())) {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "该幂等键已用于其他会员方案");
            }
            return toOrderResponse(existing);
        }

        requireCheckoutAvailable();
        VipPlanEntity plan = planRepository.findById(request.planId())
            .filter(VipPlanEntity::isActive)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "会员方案不存在"));

        if (planRepository.reserveOne(plan.getId()) != 1) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "该会员方案已售罄");
        }

        Instant now = Instant.now();
        PaymentOrderEntity order = new PaymentOrderEntity(
            "ord-" + UUID.randomUUID().toString().replace("-", ""),
            userId,
            plan.getId(),
            normalizedKey,
            plan.getAmountCents(),
            plan.getCurrency(),
            paymentProperties.getProvider(),
            now,
            now.plus(Duration.ofMinutes(Math.max(1, paymentProperties.getOrderExpireMinutes())))
        );
        try {
            return toOrderResponse(orderRepository.saveAndFlush(order));
        } catch (DataIntegrityViolationException exception) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "订单幂等键冲突，请查询原订单");
        }
    }

    @Transactional(readOnly = true)
    public PaymentOrderResponse getOrder(String userId, String orderId) {
        return orderRepository.findByIdAndUserId(orderId, userId)
            .map(this::toOrderResponse)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "订单不存在"));
    }

    @Transactional
    public PaymentOrderResponse mockPay(String userId, String orderId) {
        if (!isCheckoutAvailable()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "模拟支付仅在本地开发环境开放");
        }
        PaymentOrderEntity order = orderRepository.findLockedById(orderId)
            .filter(item -> item.getUserId().equals(userId))
            .filter(item -> MOCK_PROVIDER.equals(item.getProvider()))
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "订单不存在"));
        if (order.getStatus() == PaymentOrderStatus.PENDING && !order.getExpiresAt().isAfter(Instant.now())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "订单已过期，请重新创建订单");
        }
        completePaidOrder(order, "mock-" + UUID.randomUUID());
        return toOrderResponse(order);
    }

    @Transactional
    public UserAccount purchaseDefaultPlanForLocalUi(String userId) {
        requireCheckoutAvailable();
        String idempotencyKey = "legacy-vip-" + LocalDate.now(ZoneOffset.UTC);
        var previous = orderRepository.findFirstByUserIdAndIdempotencyKeyStartingWithOrderByCreatedAtDesc(userId, idempotencyKey);
        PaymentOrderResponse order;
        if (previous.isPresent() && previous.get().getStatus() == PaymentOrderStatus.PAID) {
            return userService.requireUser(userId);
        } else if (previous.isPresent() && previous.get().getStatus() == PaymentOrderStatus.PENDING
                && previous.get().getExpiresAt().isAfter(Instant.now())) {
            order = toOrderResponse(previous.get());
        } else {
            previous.ifPresent(old -> cancelOrder(old, PaymentOrderStatus.EXPIRED));
            String key = previous.isEmpty() ? idempotencyKey : idempotencyKey + "-" + previous.get().getId();
            order = createOrder(userId, new CreatePaymentOrderRequest(DEFAULT_PLAN_ID), key);
        }
        if (!PaymentOrderStatus.PAID.name().equals(order.status())) {
            mockPay(userId, order.id());
        }
        return userService.requireUser(userId);
    }

    @Transactional
    public void processWebhook(String provider, String rawPayload, String suppliedSignature) {
        if (!paymentProperties.getProvider().equals(provider)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "支付渠道不存在");
        }
        verifyWebhookSignature(rawPayload, suppliedSignature);
        PaymentWebhookRequest webhook = parseWebhook(rawPayload);
        validateWebhook(webhook);

        PaymentOrderEntity order = orderRepository.findLockedById(webhook.orderId())
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "订单不存在"));
        if (!order.getProvider().equals(provider)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "支付渠道与订单不一致");
        }
        if (eventRepository.existsById(webhook.eventId())) {
            return;
        }
        if (webhook.amountCents() != order.getAmountCents()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "回调金额与订单金额不一致");
        }

        String status = webhook.status().trim().toUpperCase(Locale.ROOT);
        if ("PAID".equals(status) || "SUCCESS".equals(status)) {
            completePaidOrder(order, webhook.providerTradeNo());
        } else if ("CANCELLED".equals(status) || "FAILED".equals(status)) {
            cancelOrder(order, PaymentOrderStatus.CANCELLED);
        } else {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "不支持的支付状态");
        }
        eventRepository.save(new PaymentEventEntity(webhook.eventId(), order.getId(), Instant.now()));
    }

    @Scheduled(fixedDelay = 60_000L)
    public void expirePendingOrders() {
        List<PaymentOrderEntity> expiredOrders = orderRepository.findTop100ByStatusAndExpiresAtBefore(
            PaymentOrderStatus.PENDING,
            Instant.now()
        );
        for (PaymentOrderEntity candidate : expiredOrders) {
            try {
                expirationTransaction.executeWithoutResult(status -> orderRepository.findLockedById(candidate.getId())
                    .filter(order -> !order.getExpiresAt().isAfter(Instant.now()))
                    .ifPresent(order -> cancelOrder(order, PaymentOrderStatus.EXPIRED)));
            } catch (DataAccessException exception) {
                log.warn("Could not expire order {}", candidate.getId(), exception);
            }
        }
    }

    private void completePaidOrder(PaymentOrderEntity order, String providerTradeNo) {
        if (order.getStatus() == PaymentOrderStatus.PAID) {
            return;
        }
        if (order.getStatus() != PaymentOrderStatus.PENDING) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "订单已关闭，无法完成支付");
        }
        VipPlanEntity plan = planRepository.findById(order.getPlanId())
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "会员方案不存在"));
        order.markPaid(providerTradeNo, Instant.now());
        orderRepository.save(order);
        userService.activateVip(order.getUserId(), plan.getDurationDays());
    }

    private void cancelOrder(PaymentOrderEntity order, PaymentOrderStatus terminalStatus) {
        if (order.getStatus() != PaymentOrderStatus.PENDING) {
            return;
        }
        order.markCancelled(terminalStatus);
        orderRepository.save(order);
        planRepository.releaseOne(order.getPlanId());
    }

    private PaymentWebhookRequest parseWebhook(String rawPayload) {
        try {
            return objectMapper.readValue(rawPayload, PaymentWebhookRequest.class);
        } catch (Exception exception) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "支付回调内容格式错误");
        }
    }

    private void validateWebhook(PaymentWebhookRequest webhook) {
        if (
            !StringUtils.hasText(webhook.eventId())
                || !StringUtils.hasText(webhook.orderId())
                || !StringUtils.hasText(webhook.providerTradeNo())
                || !StringUtils.hasText(webhook.status())
        ) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "支付回调缺少必要字段");
        }
        long driftSeconds = Math.abs(Instant.now().getEpochSecond() - webhook.timestamp());
        if (driftSeconds > 300) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "支付回调已过期");
        }
    }

    private void verifyWebhookSignature(String rawPayload, String suppliedSignature) {
        if (!StringUtils.hasText(suppliedSignature)) {
            throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "支付回调缺少签名");
        }
        try {
            Mac mac = Mac.getInstance("HmacSHA256");
            mac.init(new SecretKeySpec(
                paymentProperties.getWebhookSecret().getBytes(StandardCharsets.UTF_8),
                "HmacSHA256"
            ));
            String expected = HexFormat.of().formatHex(mac.doFinal(rawPayload.getBytes(StandardCharsets.UTF_8)));
            if (!MessageDigest.isEqual(
                expected.getBytes(StandardCharsets.US_ASCII),
                suppliedSignature.trim().toLowerCase(Locale.ROOT).getBytes(StandardCharsets.US_ASCII)
            )) {
                throw new ResponseStatusException(HttpStatus.UNAUTHORIZED, "支付回调签名无效");
            }
        } catch (ResponseStatusException exception) {
            throw exception;
        } catch (Exception exception) {
            throw new ResponseStatusException(HttpStatus.INTERNAL_SERVER_ERROR, "支付回调验签失败");
        }
    }

    private String normalizeIdempotencyKey(String value) {
        if (!StringUtils.hasText(value)) {
            return UUID.randomUUID().toString();
        }
        String normalized = value.trim();
        if (normalized.length() > 100) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "Idempotency-Key 不能超过 100 个字符");
        }
        return normalized;
    }

    private PaymentOrderResponse toOrderResponse(PaymentOrderEntity order) {
        String checkoutUrl = isCheckoutAvailable() && MOCK_PROVIDER.equals(order.getProvider())
            && order.getStatus() == PaymentOrderStatus.PENDING
            ? "/api/payments/orders/" + order.getId() + "/mock-pay"
            : null;
        return new PaymentOrderResponse(
            order.getId(),
            order.getPlanId(),
            order.getAmountCents(),
            order.getCurrency(),
            order.getStatus().name(),
            order.getProvider(),
            checkoutUrl,
            order.getCreatedAt().toString(),
            order.getExpiresAt().toString(),
            order.getPaidAt() == null ? null : order.getPaidAt().toString()
        );
    }

    private VipPlanResponse toPlanResponse(VipPlanEntity plan) {
        return new VipPlanResponse(
            plan.getId(),
            plan.getName(),
            plan.getAmountCents(),
            plan.getCurrency(),
            plan.getDurationDays(),
            plan.getAvailableStock(),
            isCheckoutAvailable()
        );
    }

    private void initializeDefaultPlan() {
        if (planRepository.existsById(DEFAULT_PLAN_ID)) {
            return;
        }
        planRepository.save(new VipPlanEntity(
            DEFAULT_PLAN_ID,
            "StreamFlex Pro 年度会员",
            19_900,
            "CNY",
            365,
            10_000,
            true
        ));
    }
}
