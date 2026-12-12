package com.streamflex.backend.service;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.SearchSuggestionResponse;
import com.streamflex.backend.dto.SemanticSearchResponse;
import com.streamflex.backend.model.MediaItem;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;

/** Search suggestions, popular catalog titles and content-level semantic search. */
@Service
public class SearchService {

    private final ContentService contentService;
    private final RagKnowledgeService ragKnowledgeService;
    private final AiProperties aiProperties;
    private final ViewMapper viewMapper;

    public SearchService(
        ContentService contentService,
        RagKnowledgeService ragKnowledgeService,
        AiProperties aiProperties,
        ViewMapper viewMapper
    ) {
        this.contentService = contentService;
        this.ragKnowledgeService = ragKnowledgeService;
        this.aiProperties = aiProperties;
        this.viewMapper = viewMapper;
    }

    public SearchSuggestionResponse suggest(String rawQuery) {
        String query = rawQuery == null ? "" : rawQuery.trim();
        List<SearchSuggestionResponse.Suggestion> suggestions = new ArrayList<>();
        List<MediaItem> published = contentService.listMediaItems().stream()
            .filter(item -> item.status().isPubliclyVisible())
            .toList();
        if (!query.isEmpty()) {
            var catalogQuery = new CatalogQuery(query);
            String needle = CatalogQuery.normalizeTitle(query);
            contentService.findCatalogMatches(catalogQuery).stream()
                .filter(item -> catalogQuery.score(item) > 1)
                .sorted(Comparator.comparing((MediaItem item) -> !CatalogQuery.normalizeTitle(item.title()).startsWith(needle)))
                .limit(6)
                .forEach(item -> suggestions.add(new SearchSuggestionResponse.Suggestion(
                    "media",
                    item.title(),
                    item.id(),
                    item.year() + " · " + ("series".equals(item.type()) ? "剧集" : "电影")
                )));

            Set<String> facets = new LinkedHashSet<>();
            published.forEach(item -> {
                item.genres().forEach(facets::add);
                item.tags().forEach(facets::add);
            });
            facets.stream()
                .filter(facet -> CatalogQuery.normalize(facet).contains(needle))
                .filter(facet -> !facet.equalsIgnoreCase(query))
                .limit(4)
                .forEach(facet -> suggestions.add(new SearchSuggestionResponse.Suggestion(
                    "keyword", facet, null, "分类 / 标签"
                )));
        }
        List<String> popularTitles = published.stream()
            .sorted(Comparator.comparingDouble(MediaItem::rankScore).reversed().thenComparing(MediaItem::id))
            .map(MediaItem::title)
            .filter(StringUtils::hasText)
            .map(String::trim)
            .distinct()
            .limit(6)
            .toList();
        return new SearchSuggestionResponse(query, suggestions, popularTitles);
    }

    /**
     * Searches what videos actually contain (their analysed chunks), not just their
     * titles, and returns for each matching video the moment that matched best.
     */
    public SemanticSearchResponse semantic(String rawQuery, int limit, boolean includeVip) {
        String query = rawQuery == null ? "" : rawQuery.trim();
        if (query.length() < 2 || !aiProperties.isConfigured()) {
            return new SemanticSearchResponse(query, aiProperties.isConfigured(), List.of());
        }
        int boundedLimit = Math.max(1, Math.min(limit, 12));
        List<RagKnowledgeService.RagEvidence> evidence;
        try {
            evidence = ragKnowledgeService.retrieve(query, 30, includeVip);
        } catch (AiAgentClient.AgentUnavailableException exception) {
            return new SemanticSearchResponse(query, false, List.of());
        }

        Map<String, List<RagKnowledgeService.RagEvidence>> byMedia = new LinkedHashMap<>();
        evidence.forEach(item -> byMedia.computeIfAbsent(item.mediaId(), ignored -> new ArrayList<>()).add(item));

        List<SemanticSearchResponse.Item> items = new ArrayList<>();
        Map<String, MediaItem> published = contentService.findPublishedMedia(byMedia.keySet());
        byMedia.forEach((mediaId, hits) -> {
            MediaItem media = published.get(mediaId);
            if (media == null) {
                return;
            }
            RagKnowledgeService.RagEvidence best = hits.get(0);
            // Prefer a hit that points at a concrete moment over a whole-video summary.
            RagKnowledgeService.RagEvidence moment = hits.stream()
                .filter(hit -> hit.endSeconds() > hit.startSeconds())
                .filter(hit -> !RagKnowledgeService.CHUNK_SUMMARY.equals(hit.chunkType()))
                .filter(hit -> !RagKnowledgeService.CHUNK_PLOT.equals(hit.chunkType()))
                .findFirst()
                .orElse(null);
            RagKnowledgeService.RagEvidence shown = moment == null ? best : moment;
            items.add(new SemanticSearchResponse.Item(
                viewMapper.toMediaSummary(media, contentService.resolveViewCount(media)),
                best.score(),
                moment == null ? 0 : moment.startSeconds(),
                moment == null ? 0 : moment.endSeconds(),
                moment == null || !StringUtils.hasText(moment.title()) ? "" : moment.title(),
                snippet(shown.content())
            ));
        });
        items.sort(Comparator.comparingDouble(SemanticSearchResponse.Item::score).reversed());
        return new SemanticSearchResponse(
            query,
            true,
            items.subList(0, Math.min(items.size(), boundedLimit))
        );
    }

    private String snippet(String content) {
        String normalized = content == null ? "" : content.replaceAll("\\s+", " ").trim();
        return normalized.length() <= 110 ? normalized : normalized.substring(0, 110) + "…";
    }
}
