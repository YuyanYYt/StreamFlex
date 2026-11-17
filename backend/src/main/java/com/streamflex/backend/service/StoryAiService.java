package com.streamflex.backend.service;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.AiChatMessageRequest;
import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.dto.AiChatResponse;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.UserAccount;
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
    private final ContentService contentService;
    private final RagKnowledgeService ragKnowledgeService;
    private final AiAgentClient aiAgentClient;

    public StoryAiService(
        AiProperties aiProperties,
        ContentService contentService,
        RagKnowledgeService ragKnowledgeService,
        AiAgentClient aiAgentClient
    ) {
        this.aiProperties = aiProperties;
        this.contentService = contentService;
        this.ragKnowledgeService = ragKnowledgeService;
        this.aiAgentClient = aiAgentClient;
    }

    public AiChatResponse chat(AiChatRequest request, UserAccount userAccount) {
        if (!aiProperties.isConfigured()) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "剧情 AI Agent 尚未配置");
        }
        if (!StringUtils.hasText(request.mediaId())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "剧情 AI 必须指定当前视频");
        }

        MediaItem media = contentService.requirePublicMedia(request.mediaId().trim());
        List<AiChatMessageRequest> messages = normalizeMessages(request.messages());
        String query = latestUserQuery(messages);
        if (!StringUtils.hasText(query)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "对话里至少需要一条用户消息");
        }

        RagKnowledgeService.StoryEvidence evidence;
        try {
            evidence = ragKnowledgeService.buildStoryEvidence(media.id(), query, 8);
        } catch (AiAgentClient.AgentUnavailableException exception) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, exception.getMessage());
        }
        String systemPrompt = """
            你是 StreamFlex 播放页独立的剧情与视频内容解析 AI。
            你的职责是解释当前视频的内容、时间线、核心观点、人物和产品。
            你不负责推荐其他影片，也不得引用其他视频。回答只能依据下面的本地 RAG 证据；
            如果证据不足，必须直说。引用具体内容时，用 [分:秒] 的形式标出证据里的开始时间，
            例如 [02:15]，方便观众跳转；不要编造证据中没有的时间点。

            当前视频标题：%s
            当前用户：%s

            当前视频 RAG 证据：
            %s
            """.formatted(
            media.title(),
            userAccount == null ? "访客" : userAccount.getNickname(),
            evidence.context()
        );

        try {
            AiAgentClient.AgentChatResponse response = aiAgentClient.storyChat(
                systemPrompt,
                messages.stream()
                    .map(message -> new AiAgentClient.AgentChatMessage(
                        message.role(),
                        message.content().trim()
                    ))
                    .toList()
            );
            if (!StringUtils.hasText(response.reply())) {
                throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "剧情 AI 返回了空内容");
            }
            return new AiChatResponse(
                response.reply(),
                response.model(),
                Instant.now().toString(),
                List.of(),
                evidence.citations(),
                evidence.suggestedQuestions().stream()
                    .filter(question -> !question.equals(query))
                    .limit(3)
                    .toList()
            );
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
