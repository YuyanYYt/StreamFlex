package com.streamflex.backend.service;

import com.streamflex.backend.dto.MediaSummaryView;
import com.streamflex.backend.dto.RagRecommendationResponse;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.UserAccount;
import java.util.ArrayList;
import java.util.HashSet;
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

    public RagRecommendationService(
        RagKnowledgeService ragKnowledgeService,
        AiAgentClient aiAgentClient,
        ContentService contentService
    ) {
        this.ragKnowledgeService = ragKnowledgeService;
        this.aiAgentClient = aiAgentClient;
        this.contentService = contentService;
    }

    public RagRecommendationResponse recommend(String rawQuery, Integer requestedLimit, UserAccount user) {
        String query = rawQuery.trim();
        int limit = requestedLimit == null ? 5 : Math.max(1, Math.min(requestedLimit, 10));
        List<RagKnowledgeService.RagEvidence> evidence = ragKnowledgeService.retrieve(
            query,
            Math.max(12, limit * 4)
        );
        if (evidence.isEmpty()) {
            return new RagRecommendationResponse(
                query,
                "本地知识库没有检索到相关的已解析影片，因此没有生成虚构推荐。",
                "rag-no-match",
                0,
                List.of()
            );
        }

        Map<String, List<RagKnowledgeService.RagEvidence>> evidenceByMedia = new LinkedHashMap<>();
        evidence.forEach(item ->
            evidenceByMedia.computeIfAbsent(item.mediaId(), ignored -> new ArrayList<>()).add(item)
        );
        Map<String, MediaItem> candidates = new LinkedHashMap<>();
        Map<String, MediaItem> published = contentService.findPublishedMedia(evidenceByMedia.keySet());
        evidenceByMedia.keySet().stream().filter(published::containsKey)
            .forEach(mediaId -> candidates.put(mediaId, published.get(mediaId)));
        if (candidates.isEmpty()) {
            return new RagRecommendationResponse(
                query,
                "检索命中的知识尚未绑定到已发布影片，因此没有可展示的推荐。",
                "rag-unpublished",
                evidence.size(),
                List.of()
            );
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

        List<MediaSummaryView> items = contentService.getMediaSummaries(orderedIds).stream().limit(limit).toList();
        return new RagRecommendationResponse(query, reason, model, evidence.size(), items);
    }

    public List<MediaSummaryView> findCards(String rawQuery, int requestedLimit) {
        String query = rawQuery == null ? "" : rawQuery.trim();
        if (query.isEmpty()) {
            return List.of();
        }
        int limit = Math.max(1, Math.min(requestedLimit, 6));
        List<String> mediaIds = ragKnowledgeService.retrieve(query, Math.max(12, limit * 4)).stream()
            .map(RagKnowledgeService.RagEvidence::mediaId)
            .distinct()
            .toList();
        return contentService.getMediaSummaries(mediaIds).stream().limit(limit).toList();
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
        Map<String, MediaItem> published = contentService.findPublishedMedia(interacted);
        Set<String> preferredGenres = new HashSet<>();
        Set<String> preferredTags = new HashSet<>();
        published.values().forEach(item -> {
            preferredGenres.addAll(item.genres());
            preferredTags.addAll(item.tags());
        });
        return new UserSignals(preferredGenres, preferredTags, recentMediaIds.stream().filter(published::containsKey).toList());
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

    private record UserSignals(
        Set<String> preferredGenres,
        Set<String> preferredTags,
        List<String> recentMediaIds
    ) {
    }
}
