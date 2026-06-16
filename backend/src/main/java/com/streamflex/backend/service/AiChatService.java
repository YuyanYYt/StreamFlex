package com.streamflex.backend.service;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.AiChatMessageRequest;
import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.dto.AiChatResponse;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.UserAccount;
import dev.langchain4j.data.message.AiMessage;
import dev.langchain4j.data.message.ChatMessage;
import dev.langchain4j.data.message.SystemMessage;
import dev.langchain4j.data.message.UserMessage;
import dev.langchain4j.model.chat.ChatModel;
import dev.langchain4j.model.chat.response.ChatResponse;
import dev.langchain4j.model.openai.OpenAiChatModel;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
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
    private volatile ChatModel chatModel;

    public AiChatService(
        AiProperties aiProperties,
        ContentService contentService
    ) {
        this.aiProperties = aiProperties;
        this.contentService = contentService;
    }

    public AiChatResponse chat(AiChatRequest request, UserAccount userAccount) {
        if (!aiProperties.isConfigured()) {
            throw new ResponseStatusException(
                HttpStatus.SERVICE_UNAVAILABLE,
                "AI 功能尚未配置，请先在 application.yml 中填写 streamflex.ai.base-url、model，以及需要时的 api-key，并把 enabled 设为 true"
            );
        }

        try {
            ChatResponse response = getOrCreateChatModel().chat(buildMessages(request, userAccount));
            AiMessage aiMessage = response.aiMessage();
            String reply = aiMessage == null ? null : aiMessage.text();
            if (!StringUtils.hasText(reply)) {
                throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "AI 服务返回了空内容");
            }

            String actualModelName = StringUtils.hasText(response.modelName())
                ? response.modelName()
                : aiProperties.getModel();
            return new AiChatResponse(reply, actualModelName, Instant.now().toString());
        } catch (ResponseStatusException exception) {
            throw exception;
        } catch (IllegalArgumentException exception) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "AI 配置不合法，请检查 base-url、model 或 temperature");
        } catch (Exception exception) {
            throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "AI 服务调用失败：" + resolveErrorMessage(exception));
        }
    }

    private ChatModel getOrCreateChatModel() {
        ChatModel existing = chatModel;
        if (existing != null) {
            return existing;
        }

        synchronized (this) {
            if (chatModel == null) {
                OpenAiChatModel.OpenAiChatModelBuilder builder = OpenAiChatModel.builder()
                    .baseUrl(aiProperties.resolveBaseUrl())
                    .modelName(aiProperties.getModel().trim())
                    .temperature(aiProperties.getTemperature())
                    .timeout(Duration.ofSeconds(Math.max(1, aiProperties.getReadTimeoutSeconds())));

                if (StringUtils.hasText(aiProperties.getApiKey())) {
                    builder.apiKey(aiProperties.getApiKey().trim());
                }

                chatModel = builder.build();
            }
            return chatModel;
        }
    }

    private List<ChatMessage> buildMessages(AiChatRequest request, UserAccount userAccount) {
        List<ChatMessage> messages = new ArrayList<>();
        messages.add(SystemMessage.from(buildSystemPrompt(request.mediaId(), userAccount)));

        List<AiChatMessageRequest> normalizedMessages = normalizeMessages(request.messages());
        boolean hasUserMessage = normalizedMessages.stream().anyMatch(message -> "user".equals(message.role()));
        if (!hasUserMessage) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "对话里至少需要一条用户消息");
        }

        normalizedMessages.forEach(message -> messages.add(toChatMessage(message)));
        return messages;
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
        if ("user".equals(normalized) || "assistant".equals(normalized)) {
            return normalized;
        }
        return null;
    }

    private String buildSystemPrompt(String mediaId, UserAccount userAccount) {
        StringBuilder prompt = new StringBuilder();
        String configuredPrompt = aiProperties.getSystemPrompt();
        if (StringUtils.hasText(configuredPrompt)) {
            prompt.append(configuredPrompt.trim());
        } else {
            prompt.append("你是 StreamFlex 的 AI 观影助手。");
        }

        if (userAccount != null) {
            prompt.append("\n当前用户昵称：").append(userAccount.getNickname());
            prompt.append("\n当前用户会员状态：").append(userAccount.isVipActive() ? "VIP" : "普通用户");
        }

        if (StringUtils.hasText(mediaId)) {
            prompt.append("\n\n当前影片上下文：\n").append(buildMediaContext(mediaId));
        }

        return prompt.toString();
    }

    private String buildMediaContext(String mediaId) {
        MediaItem mediaItem = contentService.requirePublicMedia(mediaId);
        StringBuilder context = new StringBuilder();
        context.append("标题：").append(mediaItem.title());
        if (StringUtils.hasText(mediaItem.subtitle())) {
            context.append("\n副标题：").append(mediaItem.subtitle());
        }
        context.append("\n类型：").append(mediaItem.type());
        context.append("\n年份：").append(mediaItem.year());
        context.append("\n地区：").append(mediaItem.region());
        context.append("\n画质：").append(mediaItem.quality());
        context.append("\n时长：").append(mediaItem.duration());
        context.append("\n评分：").append(mediaItem.rating());
        context.append("\n是否会员专享：").append(mediaItem.vipOnly() ? "是" : "否");
        if (StringUtils.hasText(mediaItem.creatorName())) {
            context.append("\n频道：").append(mediaItem.creatorName());
        }
        if (mediaItem.genres() != null && !mediaItem.genres().isEmpty()) {
            context.append("\n题材：").append(String.join(" / ", mediaItem.genres()));
        }
        if (mediaItem.tags() != null && !mediaItem.tags().isEmpty()) {
            context.append("\n标签：").append(String.join(" / ", mediaItem.tags()));
        }
        if (StringUtils.hasText(mediaItem.description())) {
            context.append("\n简介：").append(mediaItem.description());
        }
        return context.toString();
    }

    private ChatMessage toChatMessage(AiChatMessageRequest message) {
        return switch (message.role()) {
            case "assistant" -> AiMessage.from(message.content().trim());
            case "user" -> UserMessage.from(message.content().trim());
            default -> throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "暂不支持的消息角色：" + message.role());
        };
    }

    private String resolveErrorMessage(Exception exception) {
        Throwable current = exception;
        while (current != null) {
            if (StringUtils.hasText(current.getMessage())) {
                return current.getMessage();
            }
            current = current.getCause();
        }
        return exception.getClass().getSimpleName();
    }
}
