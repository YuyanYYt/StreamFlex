package com.streamflex.backend.service;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.AiChatMessageRequest;
import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.dto.AiChatResponse;
import com.streamflex.backend.model.MediaItem;
import java.time.Instant;
import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;

@Service
public class StoryAiService {

    private static final int MAX_CONTEXT_MESSAGES = 12;

    private final AiProperties aiProperties;
    private final PlaybackService playbackService;
    private final RagKnowledgeService ragKnowledgeService;
    private final AiAgentClient aiAgentClient;
    private final MediaSourceResolver mediaSourceResolver;

    public StoryAiService(
        AiProperties aiProperties,
        PlaybackService playbackService,
        RagKnowledgeService ragKnowledgeService,
        AiAgentClient aiAgentClient,
        MediaSourceResolver mediaSourceResolver
    ) {
        this.aiProperties = aiProperties;
        this.playbackService = playbackService;
        this.ragKnowledgeService = ragKnowledgeService;
        this.aiAgentClient = aiAgentClient;
        this.mediaSourceResolver = mediaSourceResolver;
    }

    public AiChatResponse chat(AiChatRequest request, String userId) {
        if (!aiProperties.isConfigured()) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "剧情 AI Agent 尚未配置");
        }
        if (!StringUtils.hasText(request.mediaId())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "剧情 AI 必须指定当前视频");
        }

        MediaItem media = playbackService.requirePlayableMedia(request.mediaId().trim(), userId);
        List<AiChatMessageRequest> messages = normalizeMessages(request.messages());
        String query = latestUserQuery(messages);
        if (!StringUtils.hasText(query)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "对话里至少需要一条用户消息");
        }

        MediaSourceResolver.Source source;
        try {
            source = mediaSourceResolver.resolve(media.videoUrl());
        } catch (IllegalArgumentException exception) {
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY, "无法读取当前影片的原片");
        }
        var anchor = StoryTimestamp.find(query);
        var agentRequest = new AiAgentClient.AgentStoryRequest(
            media.id(), media.title(), source.localPath(), source.remoteUrl(),
            anchor.isPresent() ? anchor.getAsInt() : null,
            messages.stream()
                .map(message -> new AiAgentClient.AgentChatMessage(message.role(), message.content().trim()))
                .toList(), request.playbackDigest()
        );
        try {
            var response = aiAgentClient.storyChat(agentRequest);
            if (!StringUtils.hasText(response.reply())) {
                throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "剧情 AI 返回了空内容");
            }
            MediaItem current = playbackService.requirePlayableMedia(media.id(), userId);
            if (!current.videoUrl().equals(media.videoUrl()) || !current.updatedAt().equals(media.updatedAt())) {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "回答期间片源已更新，请重新提问");
            }
            return new AiChatResponse(
                response.reply(),
                response.model(),
                Instant.now().toString(),
                List.of(),
                response.citations(),
                ragKnowledgeService.storySuggestions(media.id()).stream()
                    .filter(question -> !question.equals(query))
                    .limit(3)
                    .toList()
            );
        } catch (AiAgentClient.StoryIndexNotReadyException exception) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, exception.getMessage());
        } catch (AiAgentClient.AgentUnavailableException exception) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, exception.getMessage());
        }
    }

    private List<AiChatMessageRequest> normalizeMessages(List<AiChatMessageRequest> inputMessages) {
        List<AiChatMessageRequest> filtered = inputMessages.stream()
            .filter(message ->
                message != null
                    && StringUtils.hasText(message.role())
                    && StringUtils.hasText(message.content())
            )
            .map(message -> new AiChatMessageRequest(
                normalizeRole(message.role()),
                message.content()
            ))
            .filter(message -> message.role() != null)
            .toList();
        if (filtered.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "没有可发送的对话内容");
        }
        int fromIndex = Math.max(0, filtered.size() - MAX_CONTEXT_MESSAGES);
        return filtered.subList(fromIndex, filtered.size());
    }

    private String normalizeRole(String role) {
        String normalized = role.trim().toLowerCase();
        return "user".equals(normalized) || "assistant".equals(normalized) ? normalized : null;
    }

    private String latestUserQuery(List<AiChatMessageRequest> messages) {
        for (int index = messages.size() - 1; index >= 0; index--) {
            if ("user".equals(messages.get(index).role())) {
                return messages.get(index).content().trim();
            }
        }
        return "";
    }
}
