package com.streamflex.backend.service;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.AiChatMessageRequest;
import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.dto.AiChatResponse;
import com.streamflex.backend.model.MediaItem;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.UUID;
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
    private final StoryAiLiveTraceService liveTrace;

    public StoryAiService(
        AiProperties aiProperties,
        PlaybackService playbackService,
        RagKnowledgeService ragKnowledgeService,
        AiAgentClient aiAgentClient,
        MediaSourceResolver mediaSourceResolver,
        StoryAiLiveTraceService liveTrace
    ) {
        this.aiProperties = aiProperties;
        this.playbackService = playbackService;
        this.ragKnowledgeService = ragKnowledgeService;
        this.aiAgentClient = aiAgentClient;
        this.mediaSourceResolver = mediaSourceResolver;
        this.liveTrace = liveTrace;
    }

    public AiChatResponse chat(AiChatRequest request, String userId, String viewerId) {
        if (!aiProperties.isConfigured()) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "剧情 AI Agent 尚未配置");
        }
        if (!StringUtils.hasText(request.mediaId())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "剧情 AI 必须指定当前视频");
        }

        var version = playbackService.requirePlayableVersion(request.mediaId().trim(), userId);
        MediaItem media = version.media();
        var publication = version.publication();
        if (publication != null && request.playbackDigest() != null
            && !publication.sourceSha256().equals(request.playbackDigest())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "播放版本已变更，请刷新影片后再问");
        }
        List<AiChatMessageRequest> messages = normalizeMessages(request.messages());
        AiChatMessageRequest last = messages.get(messages.size() - 1);
        if (!"user".equals(last.role())) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "最后一条消息必须是用户提问");
        }
        String query = last.content().trim();

        MediaSourceResolver.Source source;
        try {
            source = mediaSourceResolver.resolve(media.videoUrl());
        } catch (IllegalArgumentException exception) {
            throw new ResponseStatusException(HttpStatus.UNPROCESSABLE_ENTITY, "无法读取当前影片的原片");
        }
        var anchor = StoryTimestamp.find(query);
        String runId = request.traceId() == null ? null : liveTrace.register(
            UUID.fromString(request.traceId()), media, traceOwner(userId, viewerId),
            aiProperties.getStoryReadTimeoutSeconds(), publication);
        // Legacy players may omit the digest. Pin the same existing snapshot used for playback.
        String digest = request.playbackDigest();
        if (publication == null && !source.isLocal() && digest == null) {
            var snapshot = mediaSourceResolver.remoteSnapshot(media.videoUrl());
            if (snapshot != null) digest = snapshot.getFileName().toString().substring(0, 64);
        }
        var agentRequest = new AiAgentClient.AgentStoryRequest(
            media.id(), media.title(), source.localPath(), source.remoteUrl(),
            anchor.isPresent() ? Integer.valueOf(anchor.getAsInt()) : request.anchorSeconds(),
            messages.stream()
                .map(message -> new AiAgentClient.AgentChatMessage(message.role(), message.content().trim()))
                .toList(), digest, runId,
            publication == null ? null : publication.sourceSha256(),
            publication == null ? null : publication.evidenceVersion()
        );
        try {
            var response = aiAgentClient.storyChat(agentRequest);
            if (!StringUtils.hasText(response.reply())) {
                throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "剧情 AI 返回了空内容");
            }
            var suggestions = ragKnowledgeService.storySuggestions(media.id());
            var current = playbackService.requirePlayableVersion(media.id(), userId);
            if (!current.media().videoUrl().equals(media.videoUrl()) || !current.media().updatedAt().equals(media.updatedAt())
                || !Objects.equals(publication, current.publication())) {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "回答期间片源已更新，请重新提问");
            }
            return new AiChatResponse(
                response.reply(),
                response.model(),
                Instant.now().toString(),
                List.of(),
                response.citations(),
                suggestions.stream()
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

    public Map<String, Object> liveSnapshot(UUID traceId, String mediaId, String userId, String viewerId) {
        var grant = liveTrace.resolveGrant(traceId, mediaId, traceOwner(userId, viewerId));
        if (grant == null) return Map.of("found", false, "phase", "initializing");
        var current = playbackService.requirePlayableVersion(mediaId, userId);
        if (!grant.videoUrl().equals(current.media().videoUrl()) || !grant.updatedAt().equals(current.media().updatedAt())
            || !Objects.equals(grant.publication(), current.publication())) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "片源已更新，请重新提问");
        }
        return liveTrace.buildSnapshot(grant);
    }

    private String traceOwner(String userId, String viewerId) {
        if (userId != null) return "user:" + userId;
        if (!StringUtils.hasText(viewerId) || viewerId.length() > 128) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "缺少有效的观众会话标识");
        }
        return "guest:" + viewerId;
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

}
