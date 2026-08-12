package com.streamflex.backend.controller;

import com.streamflex.backend.dto.RagRecommendationRequest;
import com.streamflex.backend.dto.RagRecommendationResponse;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.service.RagRecommendationService;
import com.streamflex.backend.service.UserService;
import jakarta.validation.Valid;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/recommendations")
public class RecommendationController {

    private final RagRecommendationService recommendationService;
    private final UserService userService;

    public RecommendationController(
        RagRecommendationService recommendationService,
        UserService userService
    ) {
        this.recommendationService = recommendationService;
        this.userService = userService;
    }

    @PostMapping
    public RagRecommendationResponse recommend(
        @Valid @RequestBody RagRecommendationRequest request,
        Authentication authentication
    ) {
        return recommendationService.recommend(
            request.query(),
            request.limit(),
            resolveUser(authentication)
        );
    }

    private UserAccount resolveUser(Authentication authentication) {
        if (authentication == null || !(authentication.getPrincipal() instanceof AuthenticatedUser authenticatedUser)) {
            return null;
        }
        return userService.requireUser(authenticatedUser.userId());
    }
}
