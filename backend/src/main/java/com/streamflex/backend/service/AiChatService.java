package com.streamflex.backend.service;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.AiChatMessageRequest;
import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.dto.AiChatResponse;
import com.streamflex.backend.dto.MediaSummaryView;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.UserAccount;
import java.time.Instant;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;

@Service
public class AiChatService {

    private static final int MAX_CONTEXT_MESSAGES = 12;
    private static final Pattern FIND_MEDIA = Pattern.compile(
        "推荐|找片|找一|找几|想找|想看|片库|播放入口|观看入口|能在哪.*看|在哪.*播|给.*链接|有.*可看"
    );

    private final AiProperties aiProperties;
    private final ContentService contentService;
    private final AiAgentClient aiAgentClient;
    private final RagKnowledgeService ragKnowledgeService;

    public AiChatService(
        AiProperties aiProperties,
        ContentService contentService,
        AiAgentClient aiAgentClient,
        RagKnowledgeService ragKnowledgeService
    ) {
        this.aiProperties = aiProperties;
        this.contentService = contentService;
        this.aiAgentClient = aiAgentClient;
        this.ragKnowledgeService = ragKnowledgeService;
    }

    public AiChatResponse chat(AiChatRequest request, UserAccount userAccount) {
        List<AiChatMessageRequest> messages = normalizeMessages(request.messages());
        String query = latestUserQuery(messages);
        if (query.isBlank()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "对话里至少需要一条用户消息");
        }

        if (!StringUtils.hasText(request.mediaId())) {
            CatalogQuery catalogQuery = new CatalogQuery(query);
            List<MediaItem> matches = contentService.findCatalogMatches(catalogQuery);
            if (FIND_MEDIA.matcher(query).find() || matches.stream().anyMatch(catalogQuery::exactTitle)) {
                return catalogReply(catalogQuery, matches, query, userAccount);
            }
        }
        if (!aiProperties.isConfigured()) {
            throw new ResponseStatusException(HttpStatus.SERVICE_UNAVAILABLE, "AI Agent 尚未配置");
        }

        String mediaContext = StringUtils.hasText(request.mediaId()) ? buildMediaContext(request.mediaId(), userAccount) : "";
        try {
            List<RagKnowledgeService.RagEvidence> evidence = ragKnowledgeService.retrieve(query, 12, userAccount != null && userAccount.isVipActive());
            AiAgentClient.AgentChatResponse response = aiAgentClient.chat(
                buildSystemPrompt(mediaContext, userAccount, evidence.stream().limit(6).toList()),
                messages.stream()
                    .map(message -> new AiAgentClient.AgentChatMessage(message.role(), message.content().trim()))
                    .toList()
            );
            if (!StringUtils.hasText(response.reply())) {
                throw new ResponseStatusException(HttpStatus.BAD_GATEWAY, "AI Agent 返回了空内容");
            }
            String reply = CatalogQuery.normalize(response.reply());
            List<String> referenced = evidence.stream()
                .filter(item -> reply.contains(CatalogQuery.normalize(item.mediaTitle())))
                .map(RagKnowledgeService.RagEvidence::mediaId).distinct().limit(3).toList();
            List<MediaSummaryView> recommendationCards = contentService.getMediaSummaries(referenced);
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

    private AiChatResponse catalogReply(CatalogQuery query, List<MediaItem> matches, String text, UserAccount user) {
        boolean titleLookup = matches.stream().anyMatch(query::mentionedTitle);
        List<String> ids = titleLookup ? matches.stream().filter(query::mentionedTitle)
            .map(MediaItem::id).toList() : matches.stream().map(MediaItem::id).toList();
        if (ids.isEmpty() && !query.namedTitle() && aiProperties.isConfigured()) {
            Set<String> published = contentService.listMediaItems().stream()
                .filter(item -> item.status().isPubliclyVisible() && query.allows(item))
                .map(MediaItem::id).collect(Collectors.toSet());
            ids = ragKnowledgeService.retrieve(text, 12, user != null && user.isVipActive()).stream()
                .filter(hit -> published.contains(hit.mediaId()) && hit.score() >= 0.20)
                .map(RagKnowledgeService.RagEvidence::mediaId).distinct().toList();
        }
        Set<String> titles = new LinkedHashSet<>();
        List<MediaSummaryView> cards = contentService.getMediaSummaries(ids).stream()
            .filter(item -> titles.add(CatalogQuery.normalize(item.title())))
            .limit(query.limit()).toList();
        String reply;
        if (cards.isEmpty()) {
            reply = "我在站内片库里没找到符合这个条件的影片。你可以换个片名、题材或关键词试试。";
        } else if (titleLookup && cards.size() == 1) {
            MediaSummaryView movie = cards.get(0);
            reply = "有，《" + movie.title() + "》已经上架，点下面的卡片就能打开播放页。";
            if (movie.vipOnly()) {
                reply += "这部需要会员。";
            }
        } else {
            reply = (cards.size() == 1 ? "可以看看这部，点卡片就能打开播放页。\n\n"
                : "可以看看这几部，点各自的卡片就能打开播放页。\n\n")
                + cards.stream().map(this::describeRecommendation).collect(Collectors.joining("\n\n"));
        }
        return new AiChatResponse(reply, "catalog-recommendation", Instant.now().toString(), cards);
    }

    private String describeRecommendation(MediaSummaryView movie) {
        String kind = "series".equals(movie.type()) ? "剧集" : "电影";
        String description = movie.description() == null ? "" : movie.description().strip();
        if (description.length() > 120) {
            description = description.substring(0, 120) + "…";
        }
        return "《" + movie.title() + "》 · " + String.join(" / ", movie.genres())
            + kind + (movie.vipOnly() ? "，需要会员。" : "，可免费观看。") + description;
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

    private String buildSystemPrompt(
        String mediaContext, UserAccount userAccount, List<RagKnowledgeService.RagEvidence> evidence
    ) {
        StringBuilder prompt = new StringBuilder();
        prompt.append(StringUtils.hasText(aiProperties.getSystemPrompt())
            ? aiProperties.getSystemPrompt().trim()
            : "你是 StreamFlex 的 AI 观影助手。");
        if (userAccount != null) {
            prompt.append("\n当前用户昵称：").append(userAccount.getNickname());
            prompt.append("\n当前用户会员状态：").append(userAccount.isVipActive() ? "VIP" : "普通用户");
        }
        if (StringUtils.hasText(mediaContext)) {
            prompt.append("\n\n当前影片上下文：\n").append(mediaContext);
        }
        prompt.append("\n\nRAG 检索证据：\n")
            .append(ragKnowledgeService.formatEvidenceContext(evidence));
        String instruction = "\n提到站内可观看的影片时，仅使用以上已核实的影片。没有候选时请说明。";
        int limit = 20_000 - instruction.length();
        if (prompt.length() > limit) {
            if (Character.isHighSurrogate(prompt.charAt(limit - 1))) limit--;
            prompt.setLength(limit);
        }
        return prompt.append(instruction).toString();
    }

    private String latestUserQuery(List<AiChatMessageRequest> messages) {
        for (int index = messages.size() - 1; index >= 0; index--) {
            if ("user".equals(messages.get(index).role())) {
                return messages.get(index).content();
            }
        }
        return "";
    }

    private String buildMediaContext(String mediaId, UserAccount user) {
        MediaItem media = contentService.requireAccessibleMedia(mediaId, user);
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
