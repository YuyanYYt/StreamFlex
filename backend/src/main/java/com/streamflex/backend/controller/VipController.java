package com.streamflex.backend.controller;

import com.streamflex.backend.dto.VipResponse;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.service.ContentService;
import com.streamflex.backend.service.PaymentService;
import com.streamflex.backend.service.UserService;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api")
public class VipController {

    private final ContentService contentService;
    private final UserService userService;
    private final PaymentService paymentService;

    public VipController(ContentService contentService, UserService userService, PaymentService paymentService) {
        this.contentService = contentService;
        this.userService = userService;
        this.paymentService = paymentService;
    }

    @GetMapping("/vip")
    public VipResponse getVip(Authentication authentication) {
        UserAccount user = null;
        if (authentication != null && authentication.getPrincipal() instanceof AuthenticatedUser authenticatedUser) {
            user = userService.requireUser(authenticatedUser.userId());
        }
        return contentService.getVip(user, paymentService.isCheckoutAvailable());
    }
}
