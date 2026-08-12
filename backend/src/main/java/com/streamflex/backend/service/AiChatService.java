package com.streamflex.backend.service;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.AiChatMessageRequest;
import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.dto.AiChatResponse;
import com.streamflex.backend.dto.MediaSummaryView;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.UserAccount;
import java.time.Instant;
import java.util.List;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;

@Service
public class AiChatService {

    private static final int MAX_CONTEXT_MESSAGES = 12;

    private final AiProperties aiProperties;
    private final ContentService contentService;
    private final AiAgentClient aiAgentClient;
    private final RagKnowledgeService ragKnowledgeService;
    private final RagRecommendationService ragRecommendationService;

    public AiChatService(
        AiProperties aiProperties,
        ContentService contentService,
        AiAgentClient aiAgentClient,
        RagKnowledgeService ragKnowledgeService,
        RagRecommendationService ragRecommendationService
    ) {
        this.aiProperties = aiProperties;
        this.contentService = contentService;
        this.aiAgentClient = aiAgentClient;
        this.ragKnowledgeService = ragKnowledgeService;
        this.ragRecommendationService = ragRecommendationService;
    }

    public AiChatResponse chat(AiChatRequest request, UserAccount userAccount) {
        if (!aiProperties.isConfigured()) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "AI Agent 尚未配置");
        }

        List<AiChatMessageRequest> messages = normalizeMessages(request.messages());
        if (messages.stream().noneMatch(message -> "user".equals(message.role()))) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "对话里至少需要一条用户消息");
        }

        try {
            AiAgentClient.AgentChatResponse response = aiAgentClient.chat(
                buildSystemPrompt(request.mediaId(), userAccount, latestUserQuery(messages)),
                messages.stream()
                    .map(message -> new AiAgentClient.AgentChatMessage(message.role(), message.content().trim()))
                    .toList()
            );
            if (!StringUtils.hasText(response.reply())) {
                throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "AI Agent 返回了空内容");
            }
            List<MediaSummaryView> recommendationCards = ragRecommendationService.findCards(
                latestUserQuery(messages),
                3
            );
            return new AiChatResponse(
                response.reply(),
                response.model(),
                Instant.now().toString(),
                recommendationCards
            );
        } catch (AiAgentClient.AgentUnavailableException exception) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, exception.getMessage());
        }
    }

    private List<AiChatMessageRequest> normalizeMessages(List<AiChatMessageRequest> inputMessages) {
        List<AiChatMessageRequest> filtered = inputMessages.stream()
            .filter(message -> message != null && StringUtils.hasText(message.role()) && StringUtils.hasText(message.content()))
            .map(message -> new AiChatMessageRequest(normalizeRole(message.role()), message.content()))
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

    private String buildSystemPrompt(String mediaId, UserAccount userAccount, String userQuery) {
        StringBuilder prompt = new StringBuilder();
        prompt.append(StringUtils.hasText(aiProperties.getSystemPrompt())
            ? aiProperties.getSystemPrompt().trim()
            : "你是 StreamFlex 的 AI 观影助手。");
        if (userAccount != null) {
            prompt.append("\n当前用户昵称：").append(userAccount.getNickname());
            prompt.append("\n当前用户会员状态：").append(userAccount.isVipActive() ? "VIP" : "普通用户");
        }
        if (StringUtils.hasText(mediaId)) {
            prompt.append("\n\n当前影片上下文：\n").append(buildMediaContext(mediaId));
        }
        if (StringUtils.hasText(userQuery)) {
            try {
                prompt.append("\n\nRAG 检索证据：\n")
                    .append(ragKnowledgeService.buildEvidenceContext(userQuery, 6))
                    .append("\n推荐影片时必须优先使用上述知识库证据，并明确影片标题；不得杜撰库外剧情。");
            } catch (Exception exception) {
                prompt.append("\n\nRAG 知识库当前未返回证据，请明确说明信息不足，不要虚构影片内容。");
            }
        }
        return prompt.toString();
    }

    private String latestUserQuery(List<AiChatMessageRequest> messages) {
        for (int index = messages.size() - 1; index >= 0; index--) {
            if ("user".equals(messages.get(index).role())) {
                return messages.get(index).content();
            }
        }
        return "";
    }

    private String buildMediaContext(String mediaId) {
        MediaItem media = contentService.requirePublicMedia(mediaId);
        return """
            标题：%s
            副标题：%s
            类型：%s
            年份：%d
            地区：%s
            评分：%.1f
            题材：%s
            标签：%s
            简介：%s
            """.formatted(
            media.title(),
            media.subtitle(),
            media.type(),
            media.year(),
            media.region(),
            media.rating(),
            String.join(" / ", media.genres()),
            String.join(" / ", media.tags()),
            media.description()
        );
    }
}
