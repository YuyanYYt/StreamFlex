package com.streamflex.backend.controller;

import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.dto.AiChatResponse;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.service.AiChatService;
import com.streamflex.backend.service.UserService;
import jakarta.validation.Valid;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/assistant")
public class AssistantController {

    private final AiChatService aiChatService;
    private final UserService userService;

    public AssistantController(AiChatService aiChatService, UserService userService) {
        this.aiChatService = aiChatService;
        this.userService = userService;
    }

    @PostMapping("/chat")
    public AiChatResponse chat(@Valid @RequestBody AiChatRequest request, Authentication authentication) {
        return aiChatService.chat(request, resolveUser(authentication));
    }

    private UserAccount resolveUser(Authentication authentication) {
        if (authentication == null || !(authentication.getPrincipal() instanceof AuthenticatedUser authenticatedUser)) {
            return null;
        }
        return userService.requireUser(authenticatedUser.userId());
    }
}
