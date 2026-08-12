package com.streamflex.backend.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.dto.MediaSummaryView;
import com.streamflex.backend.dto.RagRecommendationResponse;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.UserAccount;
import java.nio.charset.StandardCharsets;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.springframework.stereotype.Service;

@Service
public class RagRecommendationService {

    private final RagKnowledgeService ragKnowledgeService;
    private final AiAgentClient aiAgentClient;
    private final ContentService contentService;
    private final RedisSupportService redisSupportService;
    private final ObjectMapper objectMapper;

    public RagRecommendationService(
        RagKnowledgeService ragKnowledgeService,
        AiAgentClient aiAgentClient,
        ContentService contentService,
        RedisSupportService redisSupportService,
        ObjectMapper objectMapper
    ) {
        this.ragKnowledgeService = ragKnowledgeService;
        this.aiAgentClient = aiAgentClient;
        this.contentService = contentService;
        this.redisSupportService = redisSupportService;
        this.objectMapper = objectMapper;
    }

    public RagRecommendationResponse recommend(String rawQuery, Integer requestedLimit, UserAccount user) {
        String query = rawQuery.trim();
        int limit = requestedLimit == null ? 5 : Math.max(1, Math.min(requestedLimit, 10));
        String cacheKey = "rag:recommendation:" + sha256(
            (user == null ? "anonymous" : user.getId())
                + ":" + query + ":" + limit + ":" + ragKnowledgeService.knowledgeVersion()
        );
        RagRecommendationResponse cached = readCache(cacheKey);
        if (cached != null) {
            return cached;
        }
        List<RagKnowledgeService.RagEvidence> evidence = ragKnowledgeService.retrieve(
            query,
            Math.max(12, limit * 4)
        );
        if (evidence.isEmpty()) {
            return cache(cacheKey, new RagRecommendationResponse(
                query,
                "本地知识库没有检索到相关的已解析影片，因此没有生成虚构推荐。",
                "rag-no-match",
                0,
                List.of()
            ));
        }

        Map<String, List<RagKnowledgeService.RagEvidence>> evidenceByMedia = new LinkedHashMap<>();
        evidence.forEach(item ->
            evidenceByMedia.computeIfAbsent(item.mediaId(), ignored -> new ArrayList<>()).add(item)
        );
        Map<String, MediaItem> candidates = new LinkedHashMap<>();
        evidenceByMedia.keySet().forEach(mediaId ->
            contentService.findPublicMedia(mediaId).ifPresent(item -> candidates.put(mediaId, item))
        );
        if (candidates.isEmpty()) {
            return cache(cacheKey, new RagRecommendationResponse(
                query,
                "检索命中的知识尚未绑定到已发布影片，因此没有可展示的推荐。",
                "rag-unpublished",
                evidence.size(),
                List.of()
            ));
        }

        List<String> orderedIds = new ArrayList<>(candidates.keySet());
        String reason = "按本地 RAG 向量相似度排序；所有候选均来自已解析并入库的影片。";
        String model = "rag-vector-order";
        try {
            UserSignals signals = buildSignals(user);
            AiAgentClient.AgentRecommendationResponse response = aiAgentClient.recommend(
                new AiAgentClient.AgentRecommendationRequest(
                    "rag-query",
                    query,
                    new ArrayList<>(signals.preferredGenres()),
                    new ArrayList<>(signals.preferredTags()),
                    signals.recentMediaIds(),
                    candidates.values().stream()
                        .map(item -> new AiAgentClient.AgentRecommendationCandidate(
                            item.id(),
                            item.title(),
                            item.type(),
                            item.genres(),
                            item.tags(),
                            evidenceDescription(evidenceByMedia.get(item.id())),
                            item.rating(),
                            item.rankScore()
                        ))
                        .toList(),
                    limit
                )
            );
            orderedIds = mergeValidatedIds(response.mediaIds(), orderedIds, candidates);
            if (response.reason() != null && !response.reason().isBlank()) {
                reason = response.reason();
            }
            if (response.model() != null && !response.model().isBlank()) {
                model = response.model();
            }
        } catch (AiAgentClient.AgentUnavailableException ignored) {
            // RAG 检索结果本身是真实数据；模型繁忙时保留向量相似度顺序。
        }

        List<MediaSummaryView> items = contentService.getMediaSummaries(
            orderedIds.stream().limit(limit).toList()
        );
        return cache(
            cacheKey,
            new RagRecommendationResponse(query, reason, model, evidence.size(), items)
        );
    }

    public List<MediaSummaryView> findCards(String rawQuery, int requestedLimit) {
        String query = rawQuery == null ? "" : rawQuery.trim();
        if (query.isEmpty()) {
            return List.of();
        }
        int limit = Math.max(1, Math.min(requestedLimit, 6));
        LinkedHashMap<String, Boolean> mediaIds = new LinkedHashMap<>();
        ragKnowledgeService.retrieve(query, Math.max(12, limit * 4)).stream()
            .map(RagKnowledgeService.RagEvidence::mediaId)
            .filter(mediaId -> contentService.findPublicMedia(mediaId).isPresent())
            .forEach(mediaId -> mediaIds.putIfAbsent(mediaId, Boolean.TRUE));
        if (mediaIds.isEmpty()) {
            return List.of();
        }
        return contentService.getMediaSummaries(
            mediaIds.keySet().stream().limit(limit).toList()
        );
    }

    private UserSignals buildSignals(UserAccount user) {
        if (user == null) {
            return new UserSignals(Set.of(), Set.of(), List.of());
        }
        List<String> recentMediaIds = user.getHistorySnapshot().stream()
            .limit(12)
            .map(item -> item.mediaId())
            .toList();
        Set<String> interacted = new HashSet<>(user.getFavoritesSnapshot());
        interacted.addAll(recentMediaIds);
        Set<String> preferredGenres = new HashSet<>();
        Set<String> preferredTags = new HashSet<>();
        interacted.stream()
            .map(mediaId -> contentService.findMedia(mediaId).orElse(null))
            .filter(item -> item != null)
            .forEach(item -> {
                preferredGenres.addAll(item.genres());
                preferredTags.addAll(item.tags());
            });
        return new UserSignals(preferredGenres, preferredTags, recentMediaIds);
    }

    private String evidenceDescription(List<RagKnowledgeService.RagEvidence> items) {
        if (items == null) {
            return "";
        }
        return items.stream()
            .limit(4)
            .map(RagKnowledgeService.RagEvidence::content)
            .reduce((left, right) -> left + "\n" + right)
            .orElse("");
    }

    private List<String> mergeValidatedIds(
        List<String> aiIds,
        List<String> vectorIds,
        Map<String, MediaItem> candidates
    ) {
        LinkedHashMap<String, Boolean> ordered = new LinkedHashMap<>();
        if (aiIds != null) {
            aiIds.stream().filter(candidates::containsKey).forEach(id -> ordered.put(id, Boolean.TRUE));
        }
        vectorIds.forEach(id -> ordered.putIfAbsent(id, Boolean.TRUE));
        return new ArrayList<>(ordered.keySet());
    }

    private RagRecommendationResponse readCache(String cacheKey) {
        return redisSupportService.get(cacheKey).flatMap(value -> {
            try {
                return java.util.Optional.of(
                    objectMapper.readValue(value, RagRecommendationResponse.class)
                );
            } catch (Exception exception) {
                redisSupportService.delete(cacheKey);
                return java.util.Optional.empty();
            }
        }).orElse(null);
    }

    private RagRecommendationResponse cache(String cacheKey, RagRecommendationResponse response) {
        try {
            redisSupportService.set(
                cacheKey,
                objectMapper.writeValueAsString(response),
                Duration.ofMinutes(5)
            );
        } catch (Exception ignored) {
            // 缓存序列化失败不影响真实 RAG 推荐结果。
        }
        return response;
    }

    private String sha256(String value) {
        try {
            return HexFormat.of().formatHex(
                MessageDigest.getInstance("SHA-256")
                    .digest(value.getBytes(StandardCharsets.UTF_8))
            );
        } catch (Exception exception) {
            throw new IllegalStateException(exception);
        }
    }

    private record UserSignals(
        Set<String> preferredGenres,
        Set<String> preferredTags,
        List<String> recentMediaIds
    ) {
    }
}
