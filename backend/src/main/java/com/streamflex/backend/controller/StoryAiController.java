package com.streamflex.backend.controller;

import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.dto.AiChatResponse;
import com.streamflex.backend.service.StoryAiLiveTraceService;
import com.streamflex.backend.service.StoryAiService;
import jakarta.validation.Valid;
import java.util.Map;
import com.streamflex.backend.security.AuthenticatedUser;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/story-ai")
public class StoryAiController {

    private final StoryAiService storyAiService;
    private final StoryAiLiveTraceService storyAiLiveTraceService;

    public StoryAiController(StoryAiService storyAiService, StoryAiLiveTraceService storyAiLiveTraceService) {
        this.storyAiService = storyAiService;
        this.storyAiLiveTraceService = storyAiLiveTraceService;
    }

    @PostMapping("/chat")
    public AiChatResponse chat(@Valid @RequestBody AiChatRequest request, Authentication authentication) {
        String userId = authentication != null && authentication.getPrincipal() instanceof AuthenticatedUser user
            ? user.userId() : null;
        return storyAiService.chat(request, userId);
    }

    @GetMapping("/live-trace")
    public Map<String, Object> liveTrace(
        @RequestParam(defaultValue = "") String shaPrefix,
        @RequestParam(defaultValue = "0") long startedAtMs,
        @RequestParam(defaultValue = "") String question
    ) {
        return storyAiLiveTraceService.buildSnapshot(shaPrefix, startedAtMs, question);
    }
}
