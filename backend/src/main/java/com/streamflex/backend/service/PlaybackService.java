package com.streamflex.backend.service;

import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.MediaStatus;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.repository.MediaRecordRepository;
import com.streamflex.backend.security.TokenService;
import com.streamflex.backend.security.TokenService.PlaybackToken;
import com.streamflex.backend.service.RagKnowledgeService.Publication;
import com.streamflex.backend.service.RagKnowledgeService.PublicationState;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.time.Instant;
import java.util.HexFormat;
import org.springframework.core.io.ClassPathResource;
import org.springframework.core.io.FileSystemResource;
import org.springframework.core.io.Resource;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Isolation;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.web.util.UriUtils;

@Service
public class PlaybackService {

    private static final String DEMO_SOURCE = "/media/streamflex-demo.mp4";
    private static final Duration GRANT_TTL = Duration.ofMinutes(5);

    private final ContentService contentService;
    private final MediaRecordRepository mediaRecordRepository;
    private final UserService userService;
    private final MediaSourceResolver sourceResolver;
    private final TokenService tokenService;
    private final RagKnowledgeService knowledge;

    public PlaybackService(
        ContentService contentService,
        MediaRecordRepository mediaRecordRepository,
        UserService userService,
        MediaSourceResolver sourceResolver,
        TokenService tokenService,
        RagKnowledgeService knowledge
    ) {
        this.contentService = contentService;
        this.mediaRecordRepository = mediaRecordRepository;
        this.userService = userService;
        this.sourceResolver = sourceResolver;
        this.tokenService = tokenService;
        this.knowledge = knowledge;
    }

    public void validatePublication(MediaItem media) {
        if (media.status().isPubliclyVisible()) {
            if (media.vipOnly() && !isManagedSource(media.videoUrl())) {
                throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "发布会员视频前，请将视频上传到受控存储");
            }
            if (isUpload(media.videoUrl()) && hasPublishedAlias(media, !media.vipOnly())) {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "同一上传视频不能同时发布为免费与会员内容");
            }
        }
    }

    public MediaItem requirePlayableMedia(String mediaId, String userId) {
        MediaItem media = contentService.requirePublicMedia(mediaId);
        requireVipIfNeeded(media, userId);
        if (!isManagedSource(media.videoUrl()) && media.vipOnly()) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "当前会员视频需要迁移到受控存储");
        }
        return media;
    }

    public record PlayableVersion(MediaItem media, Publication publication) {}

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public PlayableVersion requirePlayableVersion(String mediaId, String userId) {
        MediaItem media = requirePlayableMedia(mediaId, userId);
        var state = knowledge.publicationState(mediaId);
        if (state.awaitingPublication()) {
            throw new ResponseStatusException(HttpStatus.CONFLICT, "剧情证据尚未就绪，请在上传中心查看建库进度");
        }
        return new PlayableVersion(media, state.publication());
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public Access issuePlayback(String mediaId, String userId) {
        MediaItem media = requirePlayableMedia(mediaId, userId);
        var state = knowledge.publicationState(mediaId);
        var snapshot = playbackSnapshot(media, state);
        if (isManagedSource(media.videoUrl())) localResource(media.videoUrl());
        else if (snapshot == null) return externalAccess(media.videoUrl());
        String version = playbackVersion(media, state.publication(), snapshot);
        return signedAccess(streamPath(mediaId, version), userId, version);
    }

    @Transactional(readOnly = true, isolation = Isolation.REPEATABLE_READ)
    public Resource openPlayback(String mediaId, String version, String credential) {
        MediaItem media = contentService.requirePublicMedia(mediaId);
        var state = knowledge.publicationState(mediaId);
        var snapshot = playbackSnapshot(media, state);
        String expected = playbackVersion(media, state.publication(), snapshot);
        if ((!isManagedSource(media.videoUrl()) && snapshot == null) || !expected.equals(version)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "播放资源已变更");
        }
        PlaybackToken grant = requireGrant(credential, streamPath(mediaId, version));
        requireVipIfNeeded(media, grant.userId());
        return snapshot == null ? localResource(media.videoUrl()) : new FileSystemResource(snapshot);
    }

    private Path playbackSnapshot(MediaItem media, PublicationState state) {
        if (isManagedSource(media.videoUrl()) || state.awaitingPublication()) return null;
        if (state.publication() == null) return sourceResolver.remoteSnapshot(media.videoUrl());
        Path snapshot = sourceResolver.remoteSnapshot(media.videoUrl(), state.publication().sourceSha256());
        if (snapshot == null) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "已发布的影片快照不可用");
        }
        return snapshot;
    }

    public Access issuePreview(String videoUrl, String userId) {
        requireActiveAdmin(userId);
        if (!isManagedSource(videoUrl)) {
            return externalAccess(videoUrl);
        }
        localResource(videoUrl);
        return signedAccess(previewPath(fingerprint(videoUrl)), userId, videoUrl);
    }

    public Resource openPreview(String sourceKey, String credential) {
        PlaybackToken grant = requireGrant(credential, previewPath(sourceKey));
        requireActiveAdmin(grant.userId());
        String source = grant.source();
        if (source == null || !isManagedSource(source) || !fingerprint(source).equals(sourceKey)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "预览资源已变更");
        }
        return localResource(source);
    }

    private Access signedAccess(String path, String userId, String source) {
        String token = tokenService.generatePlaybackToken(userId, path, source, Instant.now().plus(GRANT_TTL));
        return new Access(path, token, GRANT_TTL.toSeconds());
    }

    private PlaybackToken requireGrant(String credential, String path) {
        return tokenService.parsePlaybackToken(credential, path)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.FORBIDDEN, "播放凭据缺失或已失效"));
    }

    private void requireVipIfNeeded(MediaItem media, String userId) {
        if (contentService.requiresVip(media)) {
            if (userId == null || userService.findActiveById(userId).filter(UserAccount::isVipActive).isEmpty()) {
                throw new ResponseStatusException(HttpStatus.FORBIDDEN, "此视频需要有效的会员资格");
            }
        }
    }

    private boolean hasPublishedAlias(MediaItem media, boolean vipOnly) {
        return mediaRecordRepository.existsByVideoUrlAndIdNotAndVipOnlyAndStatus(
            media.videoUrl(), media.id(), vipOnly, MediaStatus.PUBLISHED
        );
    }

    private void requireActiveAdmin(String userId) {
        if (userId == null || userService.findActiveById(userId).filter(UserAccount::isAdmin).isEmpty()) {
            throw new ResponseStatusException(HttpStatus.FORBIDDEN, "需要管理员权限");
        }
    }

    private Resource localResource(String videoUrl) {
        if (DEMO_SOURCE.equals(videoUrl)) {
            return new ClassPathResource("static" + DEMO_SOURCE);
        }
        try {
            MediaSourceResolver.Source source = sourceResolver.resolve(videoUrl);
            return new FileSystemResource(source.localPath());
        } catch (IllegalArgumentException exception) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "视频文件不可用");
        }
    }

    private Access externalAccess(String videoUrl) {
        try {
            URI address = URI.create(videoUrl);
            if (("http".equals(address.getScheme()) || "https".equals(address.getScheme()))
                && address.getHost() != null && address.getUserInfo() == null) {
                return new Access(videoUrl, null, 0);
            }
        } catch (IllegalArgumentException ignored) {
            // Report invalid stored addresses as unavailable.
        }
        throw new ResponseStatusException(HttpStatus.NOT_FOUND, "视频地址不可用");
    }

    private static boolean isManagedSource(String videoUrl) {
        return DEMO_SOURCE.equals(videoUrl) || isUpload(videoUrl);
    }

    private static boolean isUpload(String videoUrl) {
        return videoUrl.startsWith(MediaSourceResolver.UPLOADED_VIDEO_PREFIX);
    }

    private String playbackVersion(MediaItem media, Publication publication, Path snapshot) {
        String identity = media.videoUrl() + "\n" + media.updatedAt();
        if (publication != null) {
            identity += "\n" + publication.sourceGeneration() + "\n" + publication.sourceSha256()
                + "\n" + publication.evidenceVersion();
        }
        String version = fingerprint(identity);
        // The player sends the remote source digest back with story questions.
        return snapshot == null ? version : version + "-" + snapshot.getFileName().toString().substring(0, 64);
    }

    private String streamPath(String mediaId, String version) {
        return "/api/media/" + UriUtils.encodePathSegment(mediaId, StandardCharsets.UTF_8) + "/stream/" + version;
    }

    private String previewPath(String sourceKey) {
        return "/api/media/preview/" + sourceKey + "/stream";
    }

    private String fingerprint(String source) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(source.getBytes(StandardCharsets.UTF_8)));
        } catch (NoSuchAlgorithmException exception) {
            throw new IllegalStateException(exception);
        }
    }

    public record Access(String url, String token, long expiresInSeconds) {
    }
}
