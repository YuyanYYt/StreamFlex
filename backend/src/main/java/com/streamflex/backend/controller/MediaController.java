package com.streamflex.backend.controller;

import com.streamflex.backend.dto.ActionResponse;
import com.streamflex.backend.dto.CommentRequest;
import com.streamflex.backend.dto.CommentResponse;
import com.streamflex.backend.dto.DanmakuRequest;
import com.streamflex.backend.dto.DanmakuView;
import com.streamflex.backend.dto.MediaLikeResponse;
import com.streamflex.backend.dto.MediaOutlineResponse;
import com.streamflex.backend.dto.MediaDetailResponse;
import com.streamflex.backend.dto.MediaListResponse;
import com.streamflex.backend.dto.ViewTrackResponse;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.service.ContentService;
import com.streamflex.backend.service.EngagementService;
import com.streamflex.backend.service.RagKnowledgeService;
import com.streamflex.backend.service.SearchService;
import com.streamflex.backend.service.RealtimeEventService;
import com.streamflex.backend.service.UserService;
import jakarta.validation.Valid;
import java.util.List;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/media")
public class MediaController {

    private final ContentService contentService;
    private final UserService userService;
    private final RealtimeEventService realtimeEventService;
    private final EngagementService engagementService;
    private final RagKnowledgeService ragKnowledgeService;
    private final SearchService searchService;

    public MediaController(
        ContentService contentService,
        UserService userService,
        RealtimeEventService realtimeEventService,
        EngagementService engagementService,
        RagKnowledgeService ragKnowledgeService,
        SearchService searchService
    ) {
        this.contentService = contentService;
        this.userService = userService;
        this.realtimeEventService = realtimeEventService;
        this.engagementService = engagementService;
        this.ragKnowledgeService = ragKnowledgeService;
        this.searchService = searchService;
    }

    @GetMapping
    public MediaListResponse listMedia(
        @RequestParam(required = false) String type,
        @RequestParam(required = false) String keyword,
        @RequestParam(required = false) String genre,
        @RequestParam(required = false) String year,
        @RequestParam(required = false) String region,
        @RequestParam(defaultValue = "latest") String sort,
        @RequestParam(defaultValue = "1") int page,
        @RequestParam(defaultValue = "24") int pageSize
    ) {
        if (page <= 1) {
            try {
                searchService.recordSearch(keyword);
            } catch (RuntimeException ignored) {
                // Hot-keyword statistics must never fail a catalog request.
            }
        }
        return contentService.getCatalog(type, keyword, genre, year, region, sort, page, pageSize);
    }

    @GetMapping("/{mediaId}")
    public MediaDetailResponse getMediaDetail(@PathVariable String mediaId, Authentication authentication) {
        return contentService.getMediaDetail(mediaId, resolveUser(authentication));
    }

    @PostMapping("/{mediaId}/views")
    public ViewTrackResponse trackView(
        @PathVariable String mediaId,
        @RequestHeader(value = "X-StreamFlex-Viewer", required = false) String viewerId
    ) {
        long viewCount = contentService.incrementViewCount(mediaId, viewerId);
        realtimeEventService.publishMediaMetricsChanged(mediaId);
        return new ViewTrackResponse(mediaId, viewCount);
    }

    @PostMapping("/{mediaId}/completions")
    public ActionResponse trackCompletion(@PathVariable String mediaId) {
        contentService.recordCompletion(mediaId);
        realtimeEventService.publishMediaMetricsChanged(mediaId);
        return new ActionResponse("播放完成事件已记录");
    }

    /** AI outline built at ingestion time: summary, chapter navigation and highlights. */
    @GetMapping("/{mediaId}/outline")
    public MediaOutlineResponse getOutline(@PathVariable String mediaId) {
        contentService.requirePublicMedia(mediaId);
        return ragKnowledgeService.outline(mediaId);
    }

    @GetMapping("/{mediaId}/danmaku")
    public List<DanmakuView> getDanmaku(@PathVariable String mediaId, Authentication authentication) {
        contentService.requirePublicMedia(mediaId);
        return engagementService.listDanmaku(mediaId, resolveUser(authentication));
    }

    @PostMapping("/{mediaId}/danmaku")
    public DanmakuView sendDanmaku(
        @PathVariable String mediaId,
        @Valid @RequestBody DanmakuRequest request,
        Authentication authentication
    ) {
        UserAccount user = requireUser(authentication);
        contentService.requirePublicMedia(mediaId);
        DanmakuView danmaku = engagementService.sendDanmaku(
            mediaId, user, request.content(), request.timeSeconds(), request.color()
        );
        // Other viewers receive it live; "mine" is only true in the sender's own response.
        realtimeEventService.publishDanmakuCreated(mediaId, new DanmakuView(
            danmaku.id(), danmaku.mediaId(), danmaku.nickname(), danmaku.content(),
            danmaku.timeSeconds(), danmaku.color(), false, danmaku.createdAt()
        ));
        return danmaku;
    }

    @PostMapping("/{mediaId}/likes")
    public MediaLikeResponse likeMedia(@PathVariable String mediaId, Authentication authentication) {
        return setMediaLike(mediaId, authentication, true);
    }

    @DeleteMapping("/{mediaId}/likes")
    public MediaLikeResponse unlikeMedia(@PathVariable String mediaId, Authentication authentication) {
        return setMediaLike(mediaId, authentication, false);
    }

    private MediaLikeResponse setMediaLike(String mediaId, Authentication authentication, boolean liked) {
        UserAccount user = requireUser(authentication);
        contentService.requirePublicMedia(mediaId);
        MediaLikeResponse response = engagementService.setLike(mediaId, user, liked);
        realtimeEventService.publishMediaMetricsChanged(mediaId);
        return response;
    }

    @GetMapping("/{mediaId}/comments")
    public List<CommentResponse> getComments(
        @PathVariable String mediaId,
        @RequestParam(defaultValue = "latest") String sort,
        Authentication authentication
    ) {
        return contentService.getComments(mediaId, resolveUser(authentication), sort);
    }

    @PostMapping("/{mediaId}/comments")
    public CommentResponse postComment(
        @PathVariable String mediaId,
        @Valid @RequestBody CommentRequest request,
        Authentication authentication
    ) {
        UserAccount user = requireUser(authentication);
        CommentResponse response = contentService.addComment(mediaId, user, request.content(), request.parentId());
        realtimeEventService.publishCommentsChanged("created", mediaId, response.id(), user.getId());
        return response;
    }

    @DeleteMapping("/{mediaId}/comments/{commentId}")
    public ActionResponse deleteComment(@PathVariable String mediaId, @PathVariable String commentId, Authentication authentication) {
        UserAccount user = requireUser(authentication);
        contentService.deleteComment(mediaId, commentId, user);
        realtimeEventService.publishCommentsChanged("deleted", mediaId, commentId, user.getId());
        return new ActionResponse("评论已删除");
    }

    @PostMapping("/{mediaId}/comments/{commentId}/likes")
    public CommentResponse likeComment(@PathVariable String mediaId, @PathVariable String commentId, Authentication authentication) {
        UserAccount user = requireUser(authentication);
        CommentResponse response = contentService.setCommentLike(mediaId, commentId, user, true);
        realtimeEventService.publishCommentsChanged("liked", mediaId, commentId, user.getId());
        return response;
    }

    @DeleteMapping("/{mediaId}/comments/{commentId}/likes")
    public CommentResponse unlikeComment(@PathVariable String mediaId, @PathVariable String commentId, Authentication authentication) {
        UserAccount user = requireUser(authentication);
        CommentResponse response = contentService.setCommentLike(mediaId, commentId, user, false);
        realtimeEventService.publishCommentsChanged("unliked", mediaId, commentId, user.getId());
        return response;
    }

    private UserAccount resolveUser(Authentication authentication) {
        if (authentication == null || !(authentication.getPrincipal() instanceof AuthenticatedUser authenticatedUser)) {
            return null;
        }
        return userService.requireUser(authenticatedUser.userId());
    }

    private UserAccount requireUser(Authentication authentication) {
        AuthenticatedUser authenticatedUser = (AuthenticatedUser) authentication.getPrincipal();
        return userService.requireUser(authenticatedUser.userId());
    }
}
