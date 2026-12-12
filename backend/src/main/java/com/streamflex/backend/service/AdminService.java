package com.streamflex.backend.service;

import java.util.stream.Collectors;
import com.streamflex.backend.dto.AdminCommentPageResponse;
import com.streamflex.backend.dto.AdminCommentView;
import com.streamflex.backend.dto.AdminDashboardResponse;
import com.streamflex.backend.dto.AdminMediaAnalyticsResponse;
import com.streamflex.backend.dto.AdminMediaPageResponse;
import com.streamflex.backend.dto.AdminMediaUpsertRequest;
import com.streamflex.backend.dto.AdminMediaView;
import com.streamflex.backend.dto.AdminOverview;
import com.streamflex.backend.dto.AdminTrendPoint;
import com.streamflex.backend.dto.AdminUserPageResponse;
import com.streamflex.backend.dto.AdminUserView;
import com.streamflex.backend.model.CommentItem;
import com.streamflex.backend.model.CommentStatus;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.MediaStatus;
import com.streamflex.backend.model.UserAccount;
import java.time.format.DateTimeFormatter;
import java.util.Comparator;
import java.util.List;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.util.StringUtils;
import org.springframework.web.server.ResponseStatusException;

@Service
public class AdminService {

    private final ContentService contentService;
    private final UserService userService;
    private final MediaAnalyticsService mediaAnalyticsService;
    private final RagKnowledgeService ragKnowledgeService;
    private final PlaybackService playbackService;
    private final VideoIndexService videoIndexService;
    private final ApplicationEventPublisher events;

    public AdminService(
        ContentService contentService,
        UserService userService,
        MediaAnalyticsService mediaAnalyticsService,
        RagKnowledgeService ragKnowledgeService,
        PlaybackService playbackService, VideoIndexService videoIndexService, ApplicationEventPublisher events
    ) {
        this.contentService = contentService;
        this.userService = userService;
        this.mediaAnalyticsService = mediaAnalyticsService;
        this.ragKnowledgeService = ragKnowledgeService;
        this.playbackService = playbackService;
        this.videoIndexService = videoIndexService;
        this.events = events;
    }

    public AdminDashboardResponse getDashboard() {
        List<MediaItem> allMedia = contentService.listMediaItems();
        List<UserAccount> allUsers = userService.listUsers();
        List<CommentItem> allComments = contentService.listAllComments();
        List<AdminTrendPoint> playTrend7d = mediaAnalyticsService.getAggregateTrend(7);

        var activity = allUsers.stream().collect(Collectors.toMap(UserAccount::getId, this::userActivityScore));
        return new AdminDashboardResponse(
            new AdminOverview(
                allMedia.size(),
                allMedia.stream().filter(item -> item.status().isPubliclyVisible()).count(),
                allMedia.stream().filter(item -> "movie".equals(item.type())).count(),
                allMedia.stream().filter(item -> "series".equals(item.type())).count(),
                userService.countUsers(),
                userService.countVipUsers(),
                userService.countDisabledUsers(),
                contentService.countComments(),
                contentService.getTotalViews(),
                mediaAnalyticsService.getAggregateViewsLastDays(7),
                mediaAnalyticsService.getAggregateCompletionRate(),
                userService.countTotalFavorites(),
                userService.countTotalHistoryEntries()
            ),
            playTrend7d,
            allMedia.stream()
                .sorted(contentService.byViews())
                .limit(8)
                .map(this::toAdminMediaView)
                .toList(),
            allMedia.stream()
                .sorted(Comparator.comparing(MediaItem::updatedAt).reversed())
                .limit(6)
                .map(this::toAdminMediaView)
                .toList(),
            allComments.stream()
                .limit(8)
                .map(this::toAdminCommentView)
                .toList(),
            allUsers.stream()
                .sorted(Comparator.comparingLong((UserAccount user) -> activity.get(user.getId())).reversed())
                .limit(6)
                .map(this::toAdminUserView)
                .toList()
        );
    }

    public AdminMediaPageResponse listMedia(
        String keyword,
        String type,
        String status,
        Boolean vipOnly,
        String sort,
        int page,
        int pageSize
    ) {
        int normalizedPage = normalizePage(page);
        int normalizedPageSize = normalizePageSize(pageSize, 10, 50);
        MediaStatus requestedStatus = parseOptionalMediaStatus(status);

        List<AdminMediaView> filtered = contentService.listMediaItems().stream()
            .filter(item -> !StringUtils.hasText(type) || item.type().equalsIgnoreCase(type))
            .filter(item -> requestedStatus == null || item.status() == requestedStatus)
            .filter(item -> vipOnly == null || item.vipOnly() == vipOnly)
            .filter(item -> matchesMediaKeyword(item, keyword))
            .sorted(resolveMediaSort(sort))
            .map(this::toAdminMediaView)
            .toList();

        return new AdminMediaPageResponse(
            filtered.size(),
            normalizedPage,
            normalizedPageSize,
            (long) normalizedPage * normalizedPageSize < filtered.size(),
            paginate(filtered, normalizedPage, normalizedPageSize)
        );
    }

    public AdminMediaAnalyticsResponse getMediaAnalytics(String mediaId) {
        MediaItem mediaItem = contentService.requireMedia(mediaId);
        return new AdminMediaAnalyticsResponse(
            mediaItem.id(),
            mediaItem.title(),
            mediaItem.status().name(),
            contentService.resolveViewCount(mediaItem),
            mediaAnalyticsService.getAdditionalViews(mediaItem.id()),
            mediaAnalyticsService.getCompletionCount(mediaItem.id()),
            mediaAnalyticsService.getCompletionRate(mediaItem.id()),
            contentService.countCommentsForMedia(mediaItem.id()),
            userService.countFavoritesForMedia(mediaItem.id()),
            mediaAnalyticsService.getLastViewedAt(mediaItem.id()),
            mediaAnalyticsService.getTrend(mediaItem.id(), 7),
            mediaAnalyticsService.getTrend(mediaItem.id(), 30)
        );
    }

    @Transactional
    public AdminMediaView createMedia(AdminMediaUpsertRequest request) {
        String videoUrl = request.videoUrl().trim();
        requireIndexedUpload(videoUrl);
        MediaItem media = contentService.createMedia(request);
        playbackService.validatePublication(media);
        if (isUploadedVideo(videoUrl)) {
            ragKnowledgeService.bindToMedia(videoUrl, media.id(), media.title(), 0L);
        } else {
            events.publishEvent(videoIndexService.registerSavedSource(media));
        }
        return toAdminMediaView(media);
    }

    @Transactional
    public AdminMediaView updateMedia(String mediaId, AdminMediaUpsertRequest request) {
        String videoUrl = request.videoUrl().trim();
        var row = contentService.lockForEdit(mediaId);
        boolean videoChanged = !row.toModel().videoUrl().equals(videoUrl);
        // Metadata edits can keep existing knowledge. A newly attached upload must be indexed.
        if (videoChanged) {
            requireIndexedUpload(videoUrl);
        }
        MediaItem media = contentService.updateMedia(mediaId, request);
        playbackService.validatePublication(media);
        if (isUploadedVideo(videoUrl) && ragKnowledgeService.hasKnowledge(videoUrl)) {
            ragKnowledgeService.bindToMedia(videoUrl, media.id(), media.title(), row.getSourceGeneration());
        } else if (videoChanged) {
            ragKnowledgeService.deleteByMediaId(mediaId);
            events.publishEvent(videoIndexService.registerSavedSource(media));
        }
        return toAdminMediaView(media);
    }

    @Transactional
    public void deleteMedia(String mediaId) {
        userService.purgeMediaReferences(mediaId);
        contentService.deleteMedia(mediaId);
        ragKnowledgeService.deleteByMediaId(mediaId);
    }

    private void requireIndexedUpload(String videoUrl) {
        if (!isUploadedVideo(videoUrl)) return;
        videoIndexService.lockUploadForBinding(videoUrl);
        if (!ragKnowledgeService.hasKnowledge(videoUrl)) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "视频尚未完成解析和 RAG 入库，不能保存或发布");
        }
    }

    private boolean isUploadedVideo(String videoUrl) {
        return videoUrl.startsWith(MediaSourceResolver.UPLOADED_VIDEO_PREFIX);
    }

    public AdminUserPageResponse listUsers(String keyword, Boolean vip, Boolean admin, Boolean disabled, int page, int pageSize) {
        int normalizedPage = normalizePage(page);
        int normalizedPageSize = normalizePageSize(pageSize, 10, 50);

        List<AdminUserView> filtered = userService.listUsers().stream()
            .filter(user -> matchesUserKeyword(user, keyword))
            .filter(user -> vip == null || user.isVipActive() == vip)
            .filter(user -> admin == null || user.isAdmin() == admin)
            .filter(user -> disabled == null || user.isDisabled() == disabled)
            .sorted(
                Comparator.comparing(UserAccount::isAdmin).reversed()
                    .thenComparing(UserAccount::isDisabled)
                    .thenComparing(UserAccount::getEmail)
            )
            .map(this::toAdminUserView)
            .toList();

        return new AdminUserPageResponse(
            filtered.size(),
            normalizedPage,
            normalizedPageSize,
            (long) normalizedPage * normalizedPageSize < filtered.size(),
            paginate(filtered, normalizedPage, normalizedPageSize)
        );
    }

    public AdminUserView updateUserVip(String userId, boolean active) {
        return toAdminUserView(userService.updateVipStatus(userId, active));
    }

    public AdminUserView updateUserStatus(String userId, boolean disabled) {
        return toAdminUserView(userService.updateDisabledStatus(userId, disabled));
    }

    public AdminCommentPageResponse listComments(String keyword, String status, String mediaId, int page, int pageSize) {
        int normalizedPage = normalizePage(page);
        int normalizedPageSize = normalizePageSize(pageSize, 12, 200);
        CommentStatus requestedStatus = parseOptionalCommentStatus(status);

        List<AdminCommentView> filtered = contentService.listAllComments().stream()
            .filter(comment -> requestedStatus == null || comment.status() == requestedStatus)
            .filter(comment -> !StringUtils.hasText(mediaId) || comment.mediaId().equals(mediaId))
            .map(this::toAdminCommentView)
            .filter(comment -> matchesCommentKeyword(comment, keyword))
            .toList();

        return new AdminCommentPageResponse(
            filtered.size(),
            normalizedPage,
            normalizedPageSize,
            (long) normalizedPage * normalizedPageSize < filtered.size(),
            paginate(filtered, normalizedPage, normalizedPageSize)
        );
    }

    public AdminCommentView updateCommentStatus(String commentId, String status) {
        CommentStatus targetStatus = CommentStatus.from(status, null);
        if (targetStatus == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "评论状态仅支持 VISIBLE 或 HIDDEN");
        }
        return toAdminCommentView(contentService.updateCommentStatusAsAdmin(commentId, targetStatus));
    }

    public AdminCommentView deleteComment(String commentId) {
        return toAdminCommentView(contentService.deleteCommentAsAdmin(commentId));
    }

    private AdminMediaView toAdminMediaView(MediaItem mediaItem) {
        return new AdminMediaView(
            mediaItem.id(),
            mediaItem.type(),
            mediaItem.title(),
            mediaItem.subtitle(),
            mediaItem.genres(),
            mediaItem.year(),
            mediaItem.region(),
            mediaItem.rating(),
            mediaItem.duration(),
            mediaItem.quality(),
            mediaItem.vipOnly(),
            mediaItem.posterUrl(),
            mediaItem.videoUrl(),
            mediaItem.description(),
            mediaItem.tags(),
            mediaItem.rankScore(),
            contentService.resolveViewCount(mediaItem),
            mediaItem.badge(),
            mediaItem.publishedAt(),
            mediaItem.releaseDate(),
            mediaItem.creatorName(),
            mediaItem.creatorFollowers(),
            mediaItem.status().name(),
            mediaItem.createdAt(),
            mediaItem.updatedAt(),
            contentService.countCommentsForMedia(mediaItem.id()),
            userService.countFavoritesForMedia(mediaItem.id())
        );
    }

    private AdminUserView toAdminUserView(UserAccount userAccount) {
        String vipExpireAt = userAccount.getVipExpireAt() == null
            ? null
            : DateTimeFormatter.ISO_LOCAL_DATE.format(userAccount.getVipExpireAt());
        return new AdminUserView(
            userAccount.getId(),
            userAccount.getNickname(),
            userAccount.getEmail(),
            userAccount.getAvatarUrl(),
            userAccount.isVipActive(),
            vipExpireAt,
            userAccount.isAdmin(),
            userAccount.isDisabled(),
            userAccount.getFavoritesSnapshot().size(),
            userAccount.getHistoryCount(),
            contentService.countCommentsByUser(userAccount.getId())
        );
    }

    private AdminCommentView toAdminCommentView(CommentItem commentItem) {
        MediaItem mediaItem = contentService.findMedia(commentItem.mediaId()).orElse(null);
        String mediaTitle = mediaItem == null ? "内容已删除" : mediaItem.title();
        return new AdminCommentView(
            commentItem.id(),
            commentItem.mediaId(),
            mediaTitle,
            mediaItem == null ? "" : mediaItem.type(),
            mediaItem == null ? 0 : mediaItem.year(),
            mediaItem == null ? "" : mediaItem.region(),
            mediaItem == null ? "" : mediaItem.quality(),
            mediaItem == null ? "" : mediaItem.posterUrl(),
            commentItem.userId(),
            commentItem.nickname(),
            commentItem.content(),
            commentItem.likeCount(),
            DateTimeFormatter.ISO_INSTANT.format(commentItem.createdAt()),
            commentItem.status().name()
        );
    }

    private boolean matchesMediaKeyword(MediaItem mediaItem, String keyword) {
        if (!StringUtils.hasText(keyword)) {
            return true;
        }
        String normalizedKeyword = keyword.trim().toLowerCase();
        return mediaItem.title().toLowerCase().contains(normalizedKeyword)
            || mediaItem.subtitle().toLowerCase().contains(normalizedKeyword)
            || mediaItem.description().toLowerCase().contains(normalizedKeyword)
            || mediaItem.tags().stream().anyMatch(tag -> tag.toLowerCase().contains(normalizedKeyword));
    }

    private boolean matchesUserKeyword(UserAccount userAccount, String keyword) {
        if (!StringUtils.hasText(keyword)) {
            return true;
        }
        String normalizedKeyword = keyword.trim().toLowerCase();
        return userAccount.getNickname().toLowerCase().contains(normalizedKeyword)
            || userAccount.getEmail().toLowerCase().contains(normalizedKeyword);
    }

    private boolean matchesCommentKeyword(AdminCommentView commentView, String keyword) {
        if (!StringUtils.hasText(keyword)) {
            return true;
        }
        String normalizedKeyword = keyword.trim().toLowerCase();
        return commentView.mediaTitle().toLowerCase().contains(normalizedKeyword)
            || commentView.nickname().toLowerCase().contains(normalizedKeyword)
            || commentView.content().toLowerCase().contains(normalizedKeyword);
    }

    private long userActivityScore(UserAccount userAccount) {
        return (long) userAccount.getFavoritesSnapshot().size()
            + userAccount.getHistoryCount()
            + contentService.countCommentsByUser(userAccount.getId());
    }

    private Comparator<MediaItem> resolveMediaSort(String sort) {
        if ("views".equalsIgnoreCase(sort)) {
            return contentService.byViews();
        }
        if ("created".equalsIgnoreCase(sort)) {
            return Comparator.comparing(MediaItem::createdAt).reversed();
        }
        if ("published".equalsIgnoreCase(sort)) {
            return Comparator.comparing(MediaItem::publishedAt).reversed();
        }
        return Comparator.comparing(MediaItem::updatedAt).reversed();
    }

    private MediaStatus parseOptionalMediaStatus(String status) {
        MediaStatus resolved = MediaStatus.from(status, null);
        if (status != null && !status.isBlank() && resolved == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "内容状态仅支持 DRAFT、PUBLISHED 或 HIDDEN");
        }
        return resolved;
    }

    private CommentStatus parseOptionalCommentStatus(String status) {
        CommentStatus resolved = CommentStatus.from(status, null);
        if (status != null && !status.isBlank() && resolved == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "评论状态仅支持 VISIBLE 或 HIDDEN");
        }
        return resolved;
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

    private <T> List<T> paginate(List<T> items, int page, int pageSize) {
        long offset = (long) (page - 1) * pageSize;
        if (offset >= items.size()) {
            return List.of();
        }
        int fromIndex = (int) offset;
        int toIndex = (int) Math.min(items.size(), offset + pageSize);
        return items.subList(fromIndex, toIndex);
    }
}
