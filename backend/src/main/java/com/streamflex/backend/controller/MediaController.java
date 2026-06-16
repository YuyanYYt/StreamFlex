package com.streamflex.backend.controller;

import com.streamflex.backend.dto.ActionResponse;
import com.streamflex.backend.dto.CommentRequest;
import com.streamflex.backend.dto.CommentResponse;
import com.streamflex.backend.dto.MediaDetailResponse;
import com.streamflex.backend.dto.MediaListResponse;
import com.streamflex.backend.dto.ViewTrackResponse;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.service.ContentService;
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

    public MediaController(ContentService contentService, UserService userService) {
        this.contentService = contentService;
        this.userService = userService;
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
        return new ViewTrackResponse(mediaId, contentService.incrementViewCount(mediaId, viewerId));
    }

    @PostMapping("/{mediaId}/completions")
    public ActionResponse trackCompletion(@PathVariable String mediaId) {
        contentService.recordCompletion(mediaId);
        return new ActionResponse("播放完成事件已记录");
    }

    @GetMapping("/{mediaId}/comments")
    public List<CommentResponse> getComments(@PathVariable String mediaId, Authentication authentication) {
        return contentService.getComments(mediaId, resolveUser(authentication));
    }

    @PostMapping("/{mediaId}/comments")
    public CommentResponse postComment(
        @PathVariable String mediaId,
        @Valid @RequestBody CommentRequest request,
        Authentication authentication
    ) {
        return contentService.addComment(mediaId, requireUser(authentication), request.content());
    }

    @DeleteMapping("/{mediaId}/comments/{commentId}")
    public ActionResponse deleteComment(@PathVariable String mediaId, @PathVariable String commentId, Authentication authentication) {
        contentService.deleteComment(mediaId, commentId, requireUser(authentication));
        return new ActionResponse("评论已删除");
    }

    @PostMapping("/{mediaId}/comments/{commentId}/likes")
    public CommentResponse likeComment(@PathVariable String mediaId, @PathVariable String commentId, Authentication authentication) {
        return contentService.setCommentLike(mediaId, commentId, requireUser(authentication), true);
    }

    @DeleteMapping("/{mediaId}/comments/{commentId}/likes")
    public CommentResponse unlikeComment(@PathVariable String mediaId, @PathVariable String commentId, Authentication authentication) {
        return contentService.setCommentLike(mediaId, commentId, requireUser(authentication), false);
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
