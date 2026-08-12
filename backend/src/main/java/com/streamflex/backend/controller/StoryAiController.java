package com.streamflex.backend.controller;

import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.dto.AiChatResponse;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.service.StoryAiService;
import com.streamflex.backend.service.UserService;
import jakarta.validation.Valid;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/story-ai")
public class StoryAiController {

    private final StoryAiService storyAiService;
    private final UserService userService;

    public StoryAiController(StoryAiService storyAiService, UserService userService) {
        this.storyAiService = storyAiService;
        this.userService = userService;
    }

    @PostMapping("/chat")
    public AiChatResponse chat(
        @Valid @RequestBody AiChatRequest request,
        Authentication authentication
    ) {
        return storyAiService.chat(request, resolveUser(authentication));
    }

    private UserAccount resolveUser(Authentication authentication) {
        if (
            authentication == null
                || !(authentication.getPrincipal() instanceof AuthenticatedUser authenticatedUser)
        ) {
            return null;
        }
        return userService.requireUser(authenticatedUser.userId());
    }
}
