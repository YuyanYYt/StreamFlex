package com.streamflex.backend.controller;

import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.dto.AiChatResponse;
import com.streamflex.backend.service.StoryAiService;
import jakarta.validation.Valid;
import com.streamflex.backend.security.AuthenticatedUser;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/story-ai")
public class StoryAiController {

    private final StoryAiService storyAiService;

    public StoryAiController(StoryAiService storyAiService) {
        this.storyAiService = storyAiService;
    }

    @PostMapping("/chat")
    public AiChatResponse chat(@Valid @RequestBody AiChatRequest request, Authentication authentication) {
        String userId = authentication != null && authentication.getPrincipal() instanceof AuthenticatedUser user
            ? user.userId() : null;
        return storyAiService.chat(request, userId);
    }
}
