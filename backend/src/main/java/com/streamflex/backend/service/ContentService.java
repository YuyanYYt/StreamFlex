package com.streamflex.backend.service;

import com.streamflex.backend.dto.AdminMediaUpsertRequest;
import com.streamflex.backend.dto.CommentResponse;
import com.streamflex.backend.dto.HomeResponse;
import com.streamflex.backend.dto.HomeSection;
import com.streamflex.backend.dto.MediaDetailResponse;
import com.streamflex.backend.dto.MediaListResponse;
import com.streamflex.backend.dto.MediaSummaryView;
import com.streamflex.backend.dto.RankingEntry;
import com.streamflex.backend.dto.RankingResponse;
import com.streamflex.backend.dto.SectionFeedResponse;
import com.streamflex.backend.dto.VipResponse;
import com.streamflex.backend.model.CommentItem;
import com.streamflex.backend.model.CommentLikeEntity;
import com.streamflex.backend.model.CommentRecordEntity;
import com.streamflex.backend.model.CommentStatus;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.MediaRecordEntity;
import com.streamflex.backend.model.MediaStatus;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.repository.CommentLikeRepository;
import com.streamflex.backend.repository.CommentRecordRepository;
import com.streamflex.backend.repository.MediaRecordRepository;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Collection;
import java.util.Comparator;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.HashMap;
import java.util.stream.Collectors;
import org.springframework.transaction.annotation.Transactional;
import java.util.stream.Stream;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;

@Service
public class ContentService {

    private final ViewMapper viewMapper;
    private final MediaAnalyticsService mediaAnalyticsService;
    private final RecommendationService recommendationService;
    private final MediaRecordRepository mediaRecordRepository;
    private final CommentRecordRepository commentRecordRepository;
    private final CommentLikeRepository commentLikeRepository;
    private final EngagementService engagementService;
    private final Map<String, MediaItem> mediaById = new ConcurrentHashMap<>();

    public ContentService(
        SeedDataService seedDataService,
        ViewMapper viewMapper,
        MediaAnalyticsService mediaAnalyticsService,
        RecommendationService recommendationService,
        MediaRecordRepository mediaRecordRepository,
        CommentRecordRepository commentRecordRepository,
        CommentLikeRepository commentLikeRepository,
        EngagementService engagementService
    ) {
        this.viewMapper = viewMapper;
        this.engagementService = engagementService;
        this.mediaAnalyticsService = mediaAnalyticsService;
        this.recommendationService = recommendationService;
        this.mediaRecordRepository = mediaRecordRepository;
        this.commentRecordRepository = commentRecordRepository;
        this.commentLikeRepository = commentLikeRepository;

        if (mediaRecordRepository.count() == 0) {
            mediaRecordRepository.saveAll(seedDataService.mediaItems().stream().map(MediaRecordEntity::from).toList());
        }
        mediaRecordRepository.findAll().stream()
            .map(MediaRecordEntity::toModel)
            .forEach(item -> mediaById.put(item.id(), item));

        if (commentRecordRepository.count() == 0) {
            commentRecordRepository.saveAll(seedDataService.commentItems().stream().map(CommentRecordEntity::from).toList());
        }
    }

    public HomeResponse getHome() {
        MediaItem hero = findPublicMedia("movie-1")
            .orElseGet(() -> streamPublicMedia().findFirst().orElseThrow(() ->
                new ResponseStatusException(HttpStatus.NOT_FOUND, "内容不存在")
            ));
        List<HomeSection> sections = List.of(
            previewSection("popular", 5),
            previewSection("latest", 5),
            previewSection("series", 5)
        );
        return new HomeResponse(toMediaSummary(hero), hero.badge(), sections);
    }

    public MediaListResponse getCatalog(
        String type,
        String keyword,
        String genre,
        String year,
        String region,
        String sort,
        int page,
        int pageSize
    ) {
        int normalizedPage = normalizePage(page);
        int normalizedPageSize = normalizePageSize(pageSize, 24, 48);

        List<MediaItem> baseItems = streamPublicMedia()
            .filter(item -> !StringUtils.hasText(type) || item.type().equalsIgnoreCase(type))
            .toList();

        CatalogQuery query = new CatalogQuery(keyword);
        Stream<MediaItem> filteredStream = baseItems.stream().filter(item -> query.score(item) > 0);
        if (StringUtils.hasText(genre)) {
            filteredStream = filteredStream.filter(item -> item.genres().contains(genre));
        }
        if (StringUtils.hasText(year)) {
            filteredStream = filteredStream.filter(item -> String.valueOf(item.year()).equals(year));
        }
        if (StringUtils.hasText(region)) {
            filteredStream = filteredStream.filter(item -> item.region().equals(region));
        }

        Comparator<MediaItem> order = resolveSort(sort).thenComparing(MediaItem::id);
        if (StringUtils.hasText(keyword) && "latest".equalsIgnoreCase(sort)) {
            order = Comparator.comparingInt(query::score).reversed().thenComparing(order);
        }
        List<MediaItem> filteredItems = filteredStream.sorted(order).toList();
        int total = filteredItems.size();
        List<MediaSummaryView> items = paginate(filteredItems, normalizedPage, normalizedPageSize).stream()
            .map(this::toMediaSummary)
            .toList();

        List<String> genres = baseItems.stream().flatMap(item -> item.genres().stream()).distinct().sorted().toList();
        List<Integer> years = baseItems.stream().map(MediaItem::year).distinct().sorted(Comparator.reverseOrder()).toList();
        List<String> regions = baseItems.stream().map(MediaItem::region).distinct().sorted().toList();

        return new MediaListResponse(
            total,
            normalizedPage,
            normalizedPageSize,
            (long) normalizedPage * normalizedPageSize < total,
            items,
            genres,
            years,
            regions
        );
    }

    List<MediaItem> findCatalogMatches(CatalogQuery query) {
        return streamPublicMedia()
            .filter(item -> query.score(item) > 0)
            .sorted(Comparator.comparing((MediaItem item) -> query.preferFree() && item.vipOnly())
                .thenComparing(Comparator.comparingInt(query::score).reversed())
                .thenComparing(resolveSort("latest")).thenComparing(MediaItem::id))
            .toList();
    }

    public SectionFeedResponse getSection(String sectionId, int page, int pageSize) {
        SectionDefinition definition = sectionDefinition(sectionId);
        int normalizedPage = normalizePage(page);
        int normalizedPageSize = normalizePageSize(pageSize, 18, 36);
        List<MediaItem> sourceItems = resolveSectionItems(sectionId);
        int total = sourceItems.size();

        return new SectionFeedResponse(
            definition.id(),
            definition.title(),
            definition.description(),
            total,
            normalizedPage,
            normalizedPageSize,
            (long) normalizedPage * normalizedPageSize < total,
            paginate(sourceItems, normalizedPage, normalizedPageSize).stream().map(this::toMediaSummary).toList()
        );
    }

    public MediaDetailResponse getMediaDetail(String mediaId, UserAccount userAccount) {
        MediaItem mediaItem = requirePublicMedia(mediaId);
        boolean favorited = userAccount != null && userAccount.hasFavorite(mediaId);
        boolean locked = requiresVip(mediaItem) && (userAccount == null || !userAccount.isVipActive());
        List<MediaItem> recommendationCandidates = streamPublicMedia()
            .filter(item -> !item.id().equals(mediaId))
            .toList();
        List<MediaSummaryView> recommendations = recommendationService
            .recommend(mediaItem, recommendationCandidates, userAccount, 4)
            .stream()
            .map(this::toMediaSummary)
            .toList();
        long commentsCount = countVisibleCommentsForMedia(mediaId);

        return new MediaDetailResponse(
            toMediaSummary(mediaItem),
            mediaItem.creatorName(),
            mediaItem.creatorFollowers(),
            favorited,
            locked,
            commentsCount,
            recommendations,
            engagementService.countLikes(mediaId),
            engagementService.isLikedBy(mediaId, userAccount),
            resolveResumeSeconds(mediaId, userAccount),
            mediaItem.updatedAt()
        );
    }

    public List<CommentResponse> getComments(String mediaId, UserAccount userAccount) {
        return getComments(mediaId, userAccount, "latest");
    }

    /**
     * Returns root comments and their replies as one flat list. Roots are ordered
     * by the requested sort; the client groups replies under {@code parentId}.
     */
    public List<CommentResponse> getComments(String mediaId, UserAccount userAccount, String sort) {
        requirePublicMedia(mediaId);
        String currentUserId = userAccount == null ? null : userAccount.getId();
        List<CommentItem> visible = visibleComments(mediaId);
        Map<String, Set<String>> likes = commentLikeRepository.findByCommentIdIn(
            visible.stream().map(CommentItem::id).toList()
        ).stream().collect(Collectors.groupingBy(CommentLikeEntity::getCommentId,
            Collectors.mapping(CommentLikeEntity::getUserId, Collectors.toSet())));
        Comparator<CommentItem> newestFirst = Comparator.comparing(CommentItem::createdAt).reversed();
        Comparator<CommentItem> order = "hot".equalsIgnoreCase(sort)
            ? Comparator.comparingInt((CommentItem item) -> item.likeCount() + likes.getOrDefault(item.id(), Set.of()).size())
                .reversed().thenComparing(newestFirst)
            : newestFirst;
        return visible.stream().sorted(order)
            .map(item -> toCommentResponse(item, currentUserId, likes.getOrDefault(item.id(), Set.of())))
            .toList();
    }

    @Transactional
    public CommentResponse addComment(String mediaId, UserAccount userAccount, String content) {
        return addComment(mediaId, userAccount, content, null);
    }

    @Transactional
    public CommentResponse addComment(String mediaId, UserAccount userAccount, String content, String parentId) {
        lockMedia(mediaId, true);
        String rootId = null;
        String replyToNickname = null;
        if (StringUtils.hasText(parentId)) {
            CommentItem target = requireVisibleComment(mediaId, parentId.trim());
            // Threads are two levels deep: a reply to a reply joins the same root.
            rootId = target.parentId() == null ? target.id() : target.parentId();
            replyToNickname = target.parentId() == null ? null : target.nickname();
        }
        CommentItem commentItem = new CommentItem(
            "comment-" + UUID.randomUUID().toString().replace("-", "").substring(0, 10),
            mediaId,
            userAccount.getId(),
            userAccount.getNickname(),
            content.trim(),
            0,
            Instant.now(),
            CommentStatus.VISIBLE,
            rootId,
            replyToNickname
        );
        commentRecordRepository.save(CommentRecordEntity.from(commentItem));
        return toCommentResponse(commentItem, userAccount.getId(), Set.of());
    }

    @Transactional
    public void deleteComment(String mediaId, String commentId, UserAccount userAccount) {
        lockMedia(mediaId, false);
        CommentItem commentItem = requireComment(mediaId, commentId);
        if (!commentItem.userId().equals(userAccount.getId())) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "只能删除自己的评论");
        }
        removeComment(commentItem);
    }

    @Transactional
    public CommentItem deleteCommentAsAdmin(String commentId) {
        String mediaId = commentRecordRepository.findMediaId(commentId)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "评论不存在"));
        lockMedia(mediaId, false);
        CommentItem commentItem = requireComment(mediaId, commentId);
        removeComment(commentItem);
        return commentItem;
    }

    @Transactional
    public CommentItem updateCommentStatusAsAdmin(String commentId, CommentStatus status) {
        String mediaId = commentRecordRepository.findMediaId(commentId)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "评论不存在"));
        lockMedia(mediaId, false);
        CommentItem commentItem = requireComment(mediaId, commentId);

        CommentItem updated = commentItem.withStatus(status);
        commentRecordRepository.save(CommentRecordEntity.from(updated));
        return updated;
    }

    @Transactional
    public CommentResponse setCommentLike(String mediaId, String commentId, UserAccount userAccount, boolean shouldLike) {
        lockMedia(mediaId, true);
        CommentItem commentItem = requireVisibleComment(mediaId, commentId);
        if (shouldLike) {
            commentLikeRepository.save(new CommentLikeEntity(commentId, userAccount.getId()));
        } else {
            commentLikeRepository.deleteByCommentIdAndUserId(commentId, userAccount.getId());
        }
        Set<String> likedUsers = commentLikeRepository.findByCommentIdIn(List.of(commentId)).stream()
            .map(CommentLikeEntity::getUserId).collect(Collectors.toSet());
        return toCommentResponse(commentItem, userAccount.getId(), likedUsers);
    }

    public RankingResponse getRankings() {
        List<RankingEntry> overall = toRankingEntries(streamPublicMedia().sorted(byRank()).limit(10).toList());
        List<RankingEntry> movies = toRankingEntries(streamPublicMedia().filter(item -> "movie".equals(item.type())).sorted(byRank()).limit(10).toList());
        List<RankingEntry> series = toRankingEntries(streamPublicMedia().filter(item -> "series".equals(item.type())).sorted(byRank()).limit(10).toList());
        return new RankingResponse(Instant.now().toString(), overall, movies, series);
    }

    public VipResponse getVip(UserAccount userAccount, boolean checkoutAvailable) {
        boolean vipActive = userAccount != null && userAccount.isVipActive();
        String vipExpireAt = userAccount != null && userAccount.getVipExpireAt() != null
            ? userAccount.getVipExpireAt().toString()
            : null;

        String heroTitle = vipActive
            ? "欢迎回来，" + userAccount.getNickname()
            : "开启你的专属影院";
        String heroDescription = vipActive
            ? "你已解锁全站会员权益，继续探索 4K、杜比视界与独家剧集。"
            : "成为 Pro 会员，解锁独家首播、4K 影院与更完整的观影体验。";
        String ctaLabel = vipActive ? "立即看片" : "立即开通 Pro";
        if (!vipActive && !checkoutAvailable) {
            ctaLabel = "支付渠道暂不可用";
        }

        List<HomeSection> sections = List.of(
            new HomeSection(
                "vip-premiere",
                "Pro 会员独家首播",
                "第一时间看到会员独占的新内容。",
                sortedMedia(streamPublicMedia().filter(MediaItem::vipOnly), byRank(), 4)
            ),
            new HomeSection(
                "vip-cinema",
                "4K / 杜比视界影院",
                "适合大屏和耳机一起打开的高规格内容。",
                sortedMedia(streamPublicMedia().filter(MediaItem::vipOnly), byRating(), 4)
            )
        );

        return new VipResponse(
            userAccount != null,
            vipActive,
            checkoutAvailable,
            vipExpireAt,
            heroTitle,
            heroDescription,
            ctaLabel,
            List.of("会员独家首播", "4K HDR / 杜比视界", "无广告沉浸观影", "精选片单与高规格音效"),
            sections
        );
    }

    public long incrementViewCount(String mediaId, String viewerId) {
        MediaItem mediaItem = requirePublicMedia(mediaId);
        long additionalViews = mediaAnalyticsService.recordView(mediaId, viewerId);
        return mediaItem.viewCount() + additionalViews;
    }

    public long recordCompletion(String mediaId) {
        requirePublicMedia(mediaId);
        return mediaAnalyticsService.recordCompletion(mediaId);
    }

    public long resolveViewCount(String mediaId) {
        MediaItem mediaItem = requireMedia(mediaId);
        return resolveViewCount(mediaItem);
    }

    public long getTotalViews() {
        return mediaById.values().stream().mapToLong(this::resolveViewCount).sum();
    }

    public long countComments() {
        return commentRecordRepository.count();
    }

    public long countCommentsForMedia(String mediaId) {
        return commentRecordRepository.countByMediaId(mediaId);
    }

    public long countVisibleCommentsForMedia(String mediaId) {
        return visibleComments(mediaId).size();
    }

    /** Visible comments, excluding replies whose root comment is hidden or gone. */
    private List<CommentItem> visibleComments(String mediaId) {
        List<CommentItem> comments = commentRecordRepository.findAllByMediaId(mediaId).stream()
            .map(CommentRecordEntity::toModel)
            .filter(comment -> comment.status().isVisible())
            .toList();
        Set<String> visibleRootIds = comments.stream()
            .filter(comment -> comment.parentId() == null)
            .map(CommentItem::id)
            .collect(java.util.stream.Collectors.toSet());
        return comments.stream()
            .filter(comment -> comment.parentId() == null || visibleRootIds.contains(comment.parentId()))
            .toList();
    }

    private double resolveResumeSeconds(String mediaId, UserAccount userAccount) {
        if (userAccount == null) {
            return 0;
        }
        return userAccount.getHistorySnapshot().stream()
            .filter(item -> mediaId.equals(item.mediaId()))
            .findFirst()
            // A finished video restarts from the beginning.
            .filter(item -> item.progressPercent() < 95)
            .map(item -> item.progressSeconds())
            .orElse(0.0);
    }

    public List<CommentItem> listAllComments() {
        return commentRecordRepository.findAll().stream().map(CommentRecordEntity::toModel)
            .sorted(Comparator.comparing(CommentItem::createdAt).reversed())
            .toList();
    }

    public List<MediaItem> listMediaItems() {
        return mediaById.values().stream()
            .sorted(Comparator.comparing(MediaItem::updatedAt).reversed().thenComparing(byRank()))
            .toList();
    }

    public MediaItem createMedia(AdminMediaUpsertRequest request) {
        String normalizedType = normalizeType(request.type());
        MediaStatus normalizedStatus = normalizeStatus(request.status());
        String now = Instant.now().toString();
        MediaItem mediaItem = new MediaItem(
            normalizedType + "-admin-" + UUID.randomUUID().toString().replace("-", "").substring(0, 10),
            normalizedType,
            request.title().trim(),
            safeText(request.subtitle()),
            normalizeList(request.genres()),
            request.year(),
            request.region().trim(),
            request.rating(),
            request.duration().trim(),
            request.quality().trim(),
            request.vipOnly(),
            safeText(request.posterUrl()),
            request.videoUrl().trim(),
            request.description().trim(),
            normalizeList(request.tags()),
            request.rankScore(),
            0,
            request.publishedAt().trim(),
            request.releaseDate().trim(),
            safeText(request.badge()),
            safeText(request.creatorName()),
            safeText(request.creatorFollowers()),
            normalizedStatus,
            now,
            now
        );
        mediaRecordRepository.saveAndFlush(MediaRecordEntity.from(mediaItem));
        afterCommit(() -> mediaById.put(mediaItem.id(), mediaItem));
        return mediaItem;
    }

    public MediaRecordEntity lockForEdit(String mediaId) {
        return mediaRecordRepository.findLockedById(mediaId)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "内容不存在"));
    }

    @Transactional
    public MediaItem updateMedia(String mediaId, AdminMediaUpsertRequest request) {
        MediaRecordEntity row = lockForEdit(mediaId);
        MediaItem existing = row.toModel();
        String normalizedType = normalizeType(request.type());
        MediaStatus normalizedStatus = normalizeStatus(request.status());
        MediaItem updated = new MediaItem(
            existing.id(),
            normalizedType,
            request.title().trim(),
            safeText(request.subtitle()),
            normalizeList(request.genres()),
            request.year(),
            request.region().trim(),
            request.rating(),
            request.duration().trim(),
            request.quality().trim(),
            request.vipOnly(),
            VideoPosterService.selectPoster(existing, request),
            request.videoUrl().trim(),
            request.description().trim(),
            normalizeList(request.tags()),
            request.rankScore(),
            existing.viewCount(),
            request.publishedAt().trim(),
            request.releaseDate().trim(),
            safeText(request.badge()),
            safeText(request.creatorName()),
            safeText(request.creatorFollowers()),
            normalizedStatus,
            existing.createdAt(),
            Instant.now().toString()
        );
        row.update(updated);
        mediaRecordRepository.saveAndFlush(row);
        afterCommit(() -> mediaById.put(mediaId, updated));
        return updated;
    }

    /** Applies only the cover, leaving publication, source generation, ranking and edit time intact. */
    @Transactional
    public boolean fillMissingPoster(String mediaId, String expectedSource, String posterUrl) {
        MediaRecordEntity row = lockForEdit(mediaId);
        MediaItem current = row.toModel();
        if (!current.videoUrl().equals(expectedSource) || !VideoPosterService.missing(current.posterUrl())
                || !StringUtils.hasText(posterUrl)) return false;
        row.setPosterUrl(posterUrl);
        MediaItem updated = row.toModel();
        afterCommit(() -> mediaById.replace(mediaId, current, updated));
        return true;
    }

    @Transactional
    public void deleteMedia(String mediaId) {
        lockMedia(mediaId, false);
        commentLikeRepository.deleteForMedia(mediaId);
        commentRecordRepository.deleteByMediaId(mediaId);
        engagementService.purgeMedia(mediaId);
        mediaRecordRepository.deleteById(mediaId);
        afterCommit(() -> {
            mediaById.remove(mediaId);
            mediaAnalyticsService.purgeMedia(mediaId);
        });
    }

    private void lockMedia(String mediaId, boolean requirePublic) {
        mediaRecordRepository.findLockedById(mediaId)
            .filter(media -> !requirePublic || media.toModel().status().isPubliclyVisible())
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "内容不存在"));
    }

    private void afterCommit(Runnable updateCache) {
        if (TransactionSynchronizationManager.isSynchronizationActive()) {
            TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
                @Override
                public void afterCommit() {
                    updateCache.run();
                }
            });
        } else {
            updateCache.run();
        }
    }

    public List<MediaSummaryView> getMediaSummaries(Iterable<String> mediaIds) {
        List<String> ids = new ArrayList<>();
        mediaIds.forEach(ids::add);
        Map<String, MediaItem> published = findPublishedMedia(ids);
        return ids.stream().filter(published::containsKey).map(published::get).map(this::toMediaSummary).toList();
    }

    public Map<String, MediaItem> findPublishedMedia(Collection<String> ids) {
        if (ids.isEmpty()) {
            return Map.of();
        }
        Map<String, MediaItem> published = new LinkedHashMap<>();
        mediaRecordRepository.findAllByIdInAndStatus(ids, MediaStatus.PUBLISHED)
            .forEach(item -> published.put(item.getId(), item.toModel()));
        return published;
    }

    public Optional<MediaItem> findMedia(String mediaId) {
        return Optional.ofNullable(mediaById.get(mediaId));
    }

    public Optional<MediaItem> findPublicMedia(String mediaId) {
        return findMedia(mediaId).filter(mediaItem -> mediaItem.status().isPubliclyVisible());
    }

    public MediaItem requireMedia(String mediaId) {
        MediaItem mediaItem = mediaById.get(mediaId);
        if (mediaItem == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "内容不存在");
        }
        return mediaItem;
    }

    public MediaItem requirePublicMedia(String mediaId) {
        return mediaRecordRepository.findByIdAndStatus(mediaId, MediaStatus.PUBLISHED)
            .map(MediaRecordEntity::toModel)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "内容不存在"));
    }

    public MediaItem requireAccessibleMedia(String mediaId, UserAccount user) {
        MediaItem media = requirePublicMedia(mediaId);
        if (requiresVip(media) && (user == null || !user.isVipActive())) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "此视频需要有效的会员资格");
        }
        return media;
    }

    boolean requiresVip(MediaItem media) {
        return media.vipOnly() || (media.videoUrl().startsWith(MediaSourceResolver.UPLOADED_VIDEO_PREFIX)
            && mediaRecordRepository.existsByVideoUrlAndIdNotAndVipOnlyAndStatus(
                media.videoUrl(), media.id(), true, MediaStatus.PUBLISHED
            ));
    }

    public int countCommentsByUser(String userId) {
        return commentRecordRepository.countByUserId(userId);
    }

    private void removeComment(CommentItem comment) {
        List<String> ids = new ArrayList<>();
        if (comment.parentId() == null) {
            ids.addAll(commentRecordRepository.findReplyIds(comment.id()));
        }
        ids.add(comment.id());
        commentLikeRepository.deleteByCommentIdIn(ids);
        commentRecordRepository.deleteAllByIdInBatch(ids);
    }

    private MediaSummaryView toMediaSummary(MediaItem mediaItem) {
        return viewMapper.toMediaSummary(mediaItem, resolveViewCount(mediaItem));
    }

    private List<MediaSummaryView> sortedMedia(Stream<MediaItem> items, Comparator<MediaItem> comparator, int limit) {
        return items.sorted(comparator).limit(limit).map(this::toMediaSummary).toList();
    }

    private List<RankingEntry> toRankingEntries(List<MediaItem> mediaItems) {
        List<RankingEntry> entries = new ArrayList<>();
        for (int index = 0; index < mediaItems.size(); index++) {
            entries.add(new RankingEntry(index + 1, toMediaSummary(mediaItems.get(index))));
        }
        return entries;
    }

    private Comparator<MediaItem> resolveSort(String sort) {
        if ("rating".equalsIgnoreCase(sort)) {
            return byRating();
        }
        if ("hottest".equalsIgnoreCase(sort)) {
            return byViews();
        }
        return byPublishedAt();
    }

    private Comparator<MediaItem> byRank() {
        return Comparator.comparingDouble(MediaItem::rankScore).reversed()
            .thenComparing(byViews());
    }

    private Comparator<MediaItem> byRating() {
        return Comparator.comparingDouble(MediaItem::rating).reversed()
            .thenComparing(byRank());
    }

    private Comparator<MediaItem> byPublishedAt() {
        return Comparator.comparing(MediaItem::publishedAt).reversed()
            .thenComparing(byRank());
    }

    Comparator<MediaItem> byViews() {
        Map<String, Long> views = new HashMap<>();
        return Comparator.comparingLong((MediaItem item) -> views.computeIfAbsent(item.id(), id -> resolveViewCount(item))).reversed()
            .thenComparing(Comparator.comparingDouble(MediaItem::rankScore).reversed());
    }

    private Stream<MediaItem> streamMedia() {
        return mediaById.values().stream();
    }

    private Stream<MediaItem> streamPublicMedia() {
        return streamMedia().filter(item -> item.status().isPubliclyVisible());
    }

    private HomeSection previewSection(String sectionId, int previewLimit) {
        SectionDefinition definition = sectionDefinition(sectionId);
        return new HomeSection(
            definition.id(),
            definition.title(),
            definition.description(),
            resolveSectionItems(sectionId).stream().limit(previewLimit).map(this::toMediaSummary).toList()
        );
    }

    private SectionDefinition sectionDefinition(String sectionId) {
        return switch (sectionId) {
            case "popular" -> new SectionDefinition("popular", "热门推荐", "本周播放热度最高的内容");
            case "latest" -> new SectionDefinition("latest", "最新上架", "刚刚加入片库的新鲜内容");
            case "series" -> new SectionDefinition("series", "精选剧集", "适合持续追更的剧集内容");
            default -> throw new ResponseStatusException(HttpStatus.NOT_FOUND, "专区不存在");
        };
    }

    private List<MediaItem> resolveSectionItems(String sectionId) {
        return switch (sectionId) {
            case "popular" -> streamPublicMedia()
                .filter(item -> !item.vipOnly())
                .sorted(byRank())
                .toList();
            case "latest" -> streamPublicMedia()
                .sorted(byPublishedAt())
                .toList();
            case "series" -> streamPublicMedia()
                .filter(item -> "series".equals(item.type()))
                .sorted(byRating())
                .toList();
            default -> throw new ResponseStatusException(HttpStatus.NOT_FOUND, "专区不存在");
        };
    }

    private <T> List<T> paginate(List<T> items, int page, int pageSize) {
        long offset = (long) (page - 1) * pageSize;
        if (offset >= items.size()) {
            return List.of();
        }
        int fromIndex = (int) offset;
        int toIndex = (int) Math.min(items.size(), offset + pageSize);
        return items.subList(fromIndex, toIndex);
    }

    private int normalizePage(int page) {
        return Math.max(1, page);
    }

    private int normalizePageSize(int pageSize, int defaultValue, int maxValue) {
        if (pageSize <= 0) {
            return defaultValue;
        }
        return Math.min(pageSize, maxValue);
    }

    private CommentItem requireComment(String mediaId, String commentId) {
        return commentRecordRepository.findById(commentId).map(CommentRecordEntity::toModel)
            .filter(comment -> comment.mediaId().equals(mediaId))
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "评论不存在"));
    }

    private CommentItem requireVisibleComment(String mediaId, String commentId) {
        CommentItem commentItem = requireComment(mediaId, commentId);
        if (!commentItem.status().isVisible()) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "评论不存在");
        }
        return commentItem;
    }

    private CommentResponse toCommentResponse(CommentItem commentItem, String currentUserId, Set<String> likedUsers) {
        boolean ownedByCurrentUser = currentUserId != null && currentUserId.equals(commentItem.userId());
        boolean likedByMe = currentUserId != null && likedUsers.contains(currentUserId);
        return viewMapper.toCommentResponse(
            commentItem,
            commentItem.likeCount() + likedUsers.size(),
            ownedByCurrentUser,
            likedByMe
        );
    }

    long resolveViewCount(MediaItem mediaItem) {
        return mediaItem.viewCount() + mediaAnalyticsService.getAdditionalViews(mediaItem.id());
    }

    private String normalizeType(String type) {
        String normalizedType = type == null ? "" : type.trim().toLowerCase();
        if (!"movie".equals(normalizedType) && !"series".equals(normalizedType)) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "内容类型仅支持 movie 或 series");
        }
        return normalizedType;
    }

    private MediaStatus normalizeStatus(String status) {
        MediaStatus normalizedStatus = MediaStatus.from(status, null);
        if (normalizedStatus == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "内容状态只支持 DRAFT、PUBLISHED 或 HIDDEN");
        }
        return normalizedStatus;
    }

    private List<String> normalizeList(List<String> values) {
        if (values == null) {
            return List.of();
        }
        return values.stream()
            .filter(StringUtils::hasText)
            .map(String::trim)
            .distinct()
            .toList();
    }

    private String safeText(String value) {
        return value == null ? "" : value.trim();
    }

    private record SectionDefinition(String id, String title, String description) {
    }
}
