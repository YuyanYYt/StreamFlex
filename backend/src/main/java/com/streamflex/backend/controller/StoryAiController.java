package com.streamflex.backend.controller;

import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.dto.AiChatResponse;
import org.springframework.web.bind.annotation.RequestHeader;
import java.util.UUID;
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

    public StoryAiController(StoryAiService storyAiService) {
        this.storyAiService = storyAiService;
    }

    @PostMapping("/chat")
    public AiChatResponse chat(@Valid @RequestBody AiChatRequest request, Authentication authentication,
                               @RequestHeader(value = "X-StreamFlex-Viewer", required = false) String viewerId) {
        return storyAiService.chat(request, userId(authentication), viewerId);
    }

    @GetMapping("/live-trace")
    public Map<String, Object> liveTrace(@RequestParam UUID traceId, @RequestParam String mediaId,
                                       Authentication authentication,
                                       @RequestHeader(value = "X-StreamFlex-Viewer", required = false) String viewerId) {
        return storyAiService.liveSnapshot(traceId, mediaId, userId(authentication), viewerId);
    }

    private String userId(Authentication authentication) {
        return authentication != null && authentication.getPrincipal() instanceof AuthenticatedUser user
            ? user.userId() : null;
    }
}
