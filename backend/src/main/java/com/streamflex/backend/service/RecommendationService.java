package com.streamflex.backend.service;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.UserAccount;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;

@Service
public class RecommendationService {

    private static final Duration CACHE_TTL = Duration.ofMinutes(10);

    private final AiProperties aiProperties;
    private final AiAgentClient aiAgentClient;
    private final RagKnowledgeService ragKnowledgeService;
    private final Map<String, CacheEntry> cache = new ConcurrentHashMap<>();

    public RecommendationService(
        AiProperties aiProperties,
        AiAgentClient aiAgentClient,
        RagKnowledgeService ragKnowledgeService
    ) {
        this.aiProperties = aiProperties;
        this.aiAgentClient = aiAgentClient;
        this.ragKnowledgeService = ragKnowledgeService;
    }

    public List<MediaItem> recommend(
        MediaItem current,
        List<MediaItem> candidates,
        UserAccount user,
        int limit
    ) {
        Map<String, String> analyzedDescriptions = loadAnalyzedDescriptions(candidates);
        List<MediaItem> knowledgeCandidates = candidates.stream()
            .filter(candidate -> analyzedDescriptions.containsKey(candidate.id()))
            .toList();
        if (knowledgeCandidates.isEmpty()) {
            return List.of();
        }
        UserSignals signals = buildSignals(knowledgeCandidates, user);
        List<MediaItem> fallback = knowledgeCandidates.stream()
            .sorted(Comparator.comparingDouble(
                (MediaItem candidate) -> localScore(current, candidate, signals)
            ).reversed())
            .limit(limit)
            .toList();

        if (!aiProperties.isConfigured()) {
            return fallback;
        }

        String cacheKey = (user == null ? "anonymous" : user.getId()) + ":" + current.id();
        CacheEntry cached = cache.get(cacheKey);
        if (cached != null && cached.createdAt().plus(CACHE_TTL).isAfter(Instant.now())) {
            return mapIds(cached.mediaIds(), knowledgeCandidates, fallback, limit);
        }

        try {
            List<AiAgentClient.AgentRecommendationCandidate> agentCandidates = knowledgeCandidates.stream()
                .sorted(Comparator.comparingDouble(
                    (MediaItem candidate) -> localScore(current, candidate, signals)
                ).reversed())
                .limit(24)
                .map(candidate -> new AiAgentClient.AgentRecommendationCandidate(
                    candidate.id(),
                    candidate.title(),
                    candidate.type(),
                    candidate.genres(),
                    candidate.tags(),
                    analyzedDescriptions.get(candidate.id()),
                    candidate.rating(),
                    candidate.rankScore()
                ))
                .toList();
            AiAgentClient.AgentRecommendationResponse response = aiAgentClient.recommend(
                new AiAgentClient.AgentRecommendationRequest(
                    current.id(),
                    current.title(),
                    signals.preferredGenres().stream().toList(),
                    signals.preferredTags().stream().toList(),
                    signals.recentMediaIds(),
                    agentCandidates,
                    limit
                )
            );
            List<String> ids = response.mediaIds() == null ? List.of() : response.mediaIds();
            cache.put(cacheKey, new CacheEntry(List.copyOf(ids), Instant.now()));
            return mapIds(ids, knowledgeCandidates, fallback, limit);
        } catch (AiAgentClient.AgentUnavailableException exception) {
            return fallback;
        }
    }

    private UserSignals buildSignals(List<MediaItem> candidates, UserAccount user) {
        if (user == null) {
            return new UserSignals(Set.of(), Set.of(), List.of());
        }
        Set<String> watchedOrFavorite = new HashSet<>(user.getFavoritesSnapshot());
        List<String> recentIds = user.getHistorySnapshot().stream()
            .limit(12)
            .map(item -> item.mediaId())
            .toList();
        watchedOrFavorite.addAll(recentIds);

        Set<String> genres = new HashSet<>();
        Set<String> tags = new HashSet<>();
        candidates.stream()
            .filter(item -> watchedOrFavorite.contains(item.id()))
            .forEach(item -> {
                genres.addAll(item.genres());
                tags.addAll(item.tags());
            });
        return new UserSignals(genres, tags, recentIds);
    }

    private double localScore(MediaItem current, MediaItem candidate, UserSignals signals) {
        double score = candidate.rating() * 1.8 + candidate.rankScore() * 0.08;
        score += overlap(current.genres(), candidate.genres()) * 9.0;
        score += overlap(current.tags(), candidate.tags()) * 4.0;
        score += overlap(signals.preferredGenres(), candidate.genres()) * 6.0;
        score += overlap(signals.preferredTags(), candidate.tags()) * 2.5;
        if (current.type().equals(candidate.type())) {
            score += 5.0;
        }
        if (signals.recentMediaIds().contains(candidate.id())) {
            score -= 20.0;
        }
        return score;
    }

    private int overlap(Iterable<String> left, Iterable<String> right) {
        Set<String> values = new HashSet<>();
        left.forEach(values::add);
        int count = 0;
        for (String item : right) {
            if (values.contains(item)) {
                count += 1;
            }
        }
        return count;
    }

    private List<MediaItem> mapIds(
        List<String> ids,
        List<MediaItem> candidates,
        List<MediaItem> fallback,
        int limit
    ) {
        Map<String, MediaItem> byId = new HashMap<>();
        candidates.forEach(item -> byId.put(item.id(), item));
        LinkedHashMap<String, MediaItem> ordered = new LinkedHashMap<>();
        ids.stream().map(byId::get).filter(item -> item != null).forEach(item -> ordered.put(item.id(), item));
        fallback.forEach(item -> ordered.putIfAbsent(item.id(), item));
        return new ArrayList<>(ordered.values()).stream().limit(limit).toList();
    }

    private Map<String, String> loadAnalyzedDescriptions(List<MediaItem> candidates) {
        return ragKnowledgeService.summariesForMedia(candidates.stream().map(MediaItem::id).toList());
    }

    private record UserSignals(Set<String> preferredGenres, Set<String> preferredTags, List<String> recentMediaIds) {
    }

    private record CacheEntry(List<String> mediaIds, Instant createdAt) {
    }
}
