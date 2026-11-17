package com.streamflex.backend.controller;

import com.streamflex.backend.dto.ActionResponse;
import com.streamflex.backend.dto.AdminCommentPageResponse;
import com.streamflex.backend.dto.AdminCommentStatusRequest;
import com.streamflex.backend.dto.AdminCommentView;
import com.streamflex.backend.dto.AdminDashboardResponse;
import com.streamflex.backend.dto.AdminMediaAnalyticsResponse;
import com.streamflex.backend.dto.AdminMediaPageResponse;
import com.streamflex.backend.dto.AdminMediaUpsertRequest;
import com.streamflex.backend.dto.AdminMediaView;
import com.streamflex.backend.dto.AdminUserPageResponse;
import com.streamflex.backend.dto.AdminUserStatusRequest;
import com.streamflex.backend.dto.AdminUserView;
import com.streamflex.backend.dto.AdminUserVipRequest;
import com.streamflex.backend.dto.UploadResponse;
import com.streamflex.backend.dto.VideoIndexJobView;
import com.streamflex.backend.dto.MediaAnalysisResponse;
import com.streamflex.backend.dto.KnowledgeStatusResponse;
import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.service.AdminService;
import com.streamflex.backend.service.ContentService;
import com.streamflex.backend.service.FileStorageService;
import com.streamflex.backend.service.RealtimeEventService;
import com.streamflex.backend.service.UserService;
import com.streamflex.backend.service.VideoAnalysisService;
import com.streamflex.backend.service.VideoIndexService;
import com.streamflex.backend.service.ValidatedVideoUploadService;
import com.streamflex.backend.service.RagKnowledgeService;
import jakarta.validation.Valid;
import org.springframework.http.MediaType;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.multipart.MultipartFile;

@RestController
@RequestMapping("/api/admin")
public class AdminController {

    private final AdminService adminService;
    private final UserService userService;
    private final FileStorageService fileStorageService;
    private final RealtimeEventService realtimeEventService;
    private final VideoAnalysisService videoAnalysisService;
    private final ValidatedVideoUploadService validatedVideoUploadService;
    private final RagKnowledgeService ragKnowledgeService;
    private final VideoIndexService videoIndexService;
    private final ContentService contentService;

    public AdminController(
        AdminService adminService,
        UserService userService,
        FileStorageService fileStorageService,
        RealtimeEventService realtimeEventService,
        VideoAnalysisService videoAnalysisService,
        ValidatedVideoUploadService validatedVideoUploadService,
        RagKnowledgeService ragKnowledgeService,
        VideoIndexService videoIndexService,
        ContentService contentService
    ) {
        this.videoIndexService = videoIndexService;
        this.contentService = contentService;
        this.adminService = adminService;
        this.userService = userService;
        this.fileStorageService = fileStorageService;
        this.realtimeEventService = realtimeEventService;
        this.videoAnalysisService = videoAnalysisService;
        this.validatedVideoUploadService = validatedVideoUploadService;
        this.ragKnowledgeService = ragKnowledgeService;
    }

    @GetMapping("/dashboard")
    public AdminDashboardResponse dashboard(Authentication authentication) {
        requireAdmin(authentication);
        return adminService.getDashboard();
    }

    @GetMapping("/media")
    public AdminMediaPageResponse listMedia(
        @RequestParam(required = false) String keyword,
        @RequestParam(required = false) String type,
        @RequestParam(required = false) String status,
        @RequestParam(required = false) Boolean vipOnly,
        @RequestParam(defaultValue = "updated") String sort,
        @RequestParam(defaultValue = "1") int page,
        @RequestParam(defaultValue = "10") int pageSize,
        Authentication authentication
    ) {
        requireAdmin(authentication);
        return adminService.listMedia(keyword, type, status, vipOnly, sort, page, pageSize);
    }

    @GetMapping("/media/{mediaId}/analytics")
    public AdminMediaAnalyticsResponse mediaAnalytics(@PathVariable String mediaId, Authentication authentication) {
        requireAdmin(authentication);
        return adminService.getMediaAnalytics(mediaId);
    }

    @PostMapping("/media/{mediaId}/analysis")
    public MediaAnalysisResponse analyzeMedia(@PathVariable String mediaId, Authentication authentication) {
        requireAdmin(authentication);
        return videoAnalysisService.queue(mediaId);
    }

    @GetMapping("/media/{mediaId}/analysis")
    public MediaAnalysisResponse mediaAnalysis(@PathVariable String mediaId, Authentication authentication) {
        requireAdmin(authentication);
        return videoAnalysisService.get(mediaId);
    }

    @GetMapping("/media/{mediaId}/knowledge")
    public KnowledgeStatusResponse mediaKnowledge(
        @PathVariable String mediaId,
        Authentication authentication
    ) {
        requireAdmin(authentication);
        return ragKnowledgeService.knowledgeStatus(mediaId);
    }

    /** Rebuilds the knowledge base of a published or draft video from its current file. */
    @PostMapping("/media/{mediaId}/knowledge/reindex")
    public VideoIndexJobView reindexMediaKnowledge(
        @PathVariable String mediaId,
        @RequestParam(defaultValue = "false") boolean force,
        Authentication authentication
    ) {
        requireAdmin(authentication);
        return videoIndexService.submitReindex(mediaId, force);
    }

    @GetMapping("/media/{mediaId}/knowledge/job")
    public VideoIndexJobView mediaKnowledgeJob(@PathVariable String mediaId, Authentication authentication) {
        requireAdmin(authentication);
        return videoIndexService.latestJobForMedia(mediaId);
    }

    @GetMapping("/knowledge/jobs")
    public java.util.List<VideoIndexJobView> knowledgeJobs(Authentication authentication) {
        requireAdmin(authentication);
        return videoIndexService.recentJobs();
    }

    @PostMapping("/media")
    public AdminMediaView createMedia(@Valid @RequestBody AdminMediaUpsertRequest request, Authentication authentication) {
        requireAdmin(authentication);
        requireIndexedUpload(request.videoUrl());
        AdminMediaView media = adminService.createMedia(request);
        bindUploadedKnowledge(request.videoUrl(), media);
        realtimeEventService.publishMediaChanged("created", media.id());
        return media;
    }

    @PutMapping("/media/{mediaId}")
    public AdminMediaView updateMedia(
        @PathVariable String mediaId,
        @Valid @RequestBody AdminMediaUpsertRequest request,
        Authentication authentication
    ) {
        synchronized (contentService) {
            requireAdmin(authentication);
            boolean videoChanged = contentService.findMedia(mediaId)
                .map(existing -> !existing.videoUrl().equals(request.videoUrl()))
                .orElse(true);
            // Editing metadata never needs a re-index; only a newly attached upload must be indexed first.
            if (videoChanged) {
                requireIndexedUpload(request.videoUrl());
            }
            AdminMediaView media = adminService.updateMedia(mediaId, request);
            boolean indexedUpload = request.videoUrl() != null
                && request.videoUrl().startsWith("/uploads/videos/")
                && ragKnowledgeService.hasKnowledge(request.videoUrl());
            if (indexedUpload) {
                bindUploadedKnowledge(request.videoUrl(), media);
            } else if (videoChanged) {
                // Knowledge describing the replaced video would answer about the wrong content.
                ragKnowledgeService.deleteByMediaId(mediaId);
            }
            realtimeEventService.publishMediaChanged("updated", media.id());
            return media;
        }
    }

    @DeleteMapping("/media/{mediaId}")
    public ActionResponse deleteMedia(@PathVariable String mediaId, Authentication authentication) {
        synchronized (contentService) {
            requireAdmin(authentication);
            adminService.deleteMedia(mediaId);
            ragKnowledgeService.deleteByMediaId(mediaId);
            realtimeEventService.publishMediaChanged("deleted", mediaId);
            return new ActionResponse("内容已删除");
        }
    }

    @PostMapping(value = "/uploads/poster", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public UploadResponse uploadPoster(@RequestParam("file") MultipartFile file, Authentication authentication) {
        requireAdmin(authentication);
        return fileStorageService.storePoster(file);
    }

    @PostMapping(value = "/uploads/video", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public UploadResponse uploadVideo(@RequestParam("file") MultipartFile file, Authentication authentication) {
        requireAdmin(authentication);
        return validatedVideoUploadService.uploadAndIndex(file);
    }

    /**
     * Asynchronous upload: the file is stored and a background job understands, chunks
     * and embeds it. Poll the job for stage and progress until it is READY or FAILED.
     */
    @PostMapping(value = "/uploads/video/jobs", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public VideoIndexJobView uploadVideoAsync(@RequestParam("file") MultipartFile file, Authentication authentication) {
        requireAdmin(authentication);
        return videoIndexService.submitUpload(file);
    }

    @GetMapping("/uploads/video/jobs/{jobId}")
    public VideoIndexJobView uploadVideoJob(@PathVariable String jobId, Authentication authentication) {
        requireAdmin(authentication);
        return videoIndexService.getJob(jobId);
    }

    @GetMapping("/users")
    public AdminUserPageResponse listUsers(
        @RequestParam(required = false) String keyword,
        @RequestParam(required = false) Boolean vip,
        @RequestParam(required = false) Boolean admin,
        @RequestParam(required = false) Boolean disabled,
        @RequestParam(defaultValue = "1") int page,
        @RequestParam(defaultValue = "10") int pageSize,
        Authentication authentication
    ) {
        requireAdmin(authentication);
        return adminService.listUsers(keyword, vip, admin, disabled, page, pageSize);
    }

    @PutMapping("/users/{userId}/vip")
    public AdminUserView updateUserVip(
        @PathVariable String userId,
        @RequestBody AdminUserVipRequest request,
        Authentication authentication
    ) {
        requireAdmin(authentication);
        AdminUserView user = adminService.updateUserVip(userId, request.vipActive());
        realtimeEventService.publishUserChanged("vip-updated", user.id());
        return user;
    }

    @PutMapping("/users/{userId}/status")
    public AdminUserView updateUserStatus(
        @PathVariable String userId,
        @RequestBody AdminUserStatusRequest request,
        Authentication authentication
    ) {
        requireAdmin(authentication);
        AdminUserView user = adminService.updateUserStatus(userId, request.disabled());
        realtimeEventService.publishUserChanged("status-updated", user.id());
        return user;
    }

    @GetMapping("/comments")
    public AdminCommentPageResponse listComments(
        @RequestParam(required = false) String keyword,
        @RequestParam(required = false) String status,
        @RequestParam(required = false) String mediaId,
        @RequestParam(defaultValue = "1") int page,
        @RequestParam(defaultValue = "12") int pageSize,
        Authentication authentication
    ) {
        requireAdmin(authentication);
        return adminService.listComments(keyword, status, mediaId, page, pageSize);
    }

    @PutMapping("/comments/{commentId}/status")
    public AdminCommentView updateCommentStatus(
        @PathVariable String commentId,
        @RequestBody AdminCommentStatusRequest request,
        Authentication authentication
    ) {
        requireAdmin(authentication);
        AdminCommentView comment = adminService.updateCommentStatus(commentId, request.status());
        realtimeEventService.publishCommentsChanged("moderated", comment.mediaId(), comment.id(), comment.userId());
        return comment;
    }

    @DeleteMapping("/comments/{commentId}")
    public ActionResponse deleteComment(@PathVariable String commentId, Authentication authentication) {
        requireAdmin(authentication);
        AdminCommentView comment = adminService.deleteComment(commentId);
        realtimeEventService.publishCommentsChanged("deleted", comment.mediaId(), comment.id(), comment.userId());
        return new ActionResponse("评论已删除");
    }

    private void requireAdmin(Authentication authentication) {
        AuthenticatedUser authenticatedUser = (AuthenticatedUser) authentication.getPrincipal();
        userService.requireAdmin(authenticatedUser.userId());
    }

    /** Checked before saving, so a video that is still being indexed never creates a half-published item. */
    private void requireIndexedUpload(String videoUrl) {
        if (videoUrl != null && videoUrl.startsWith("/uploads/videos/") && !ragKnowledgeService.hasKnowledge(videoUrl)) {
            throw new org.springframework.web.server.ResponseStatusException(
                org.springframework.http.HttpStatus.CONFLICT,
                "视频尚未完成解析和 RAG 入库，不能保存或发布"
            );
        }
    }

    private void bindUploadedKnowledge(String videoUrl, AdminMediaView media) {
        if (videoUrl != null && videoUrl.startsWith("/uploads/videos/")) {
            ragKnowledgeService.bindToMedia(videoUrl, media.id(), media.title());
        }
    }
}
