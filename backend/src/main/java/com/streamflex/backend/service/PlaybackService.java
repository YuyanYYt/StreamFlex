package com.streamflex.backend.service;

import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.MediaStatus;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.repository.MediaRecordRepository;
import com.streamflex.backend.security.TokenService;
import com.streamflex.backend.security.TokenService.PlaybackToken;
import java.net.URI;
import java.nio.charset.StandardCharsets;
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

    public PlaybackService(
        ContentService contentService,
        MediaRecordRepository mediaRecordRepository,
        UserService userService,
        MediaSourceResolver sourceResolver,
        TokenService tokenService
    ) {
        this.contentService = contentService;
        this.mediaRecordRepository = mediaRecordRepository;
        this.userService = userService;
        this.sourceResolver = sourceResolver;
        this.tokenService = tokenService;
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

    public Access issuePlayback(String mediaId, String userId) {
        MediaItem media = requirePlayableMedia(mediaId, userId);
        if (!isManagedSource(media.videoUrl())) {
            var snapshot = sourceResolver.remoteSnapshot(media.videoUrl());
            if (snapshot != null) {
                String version = snapshotVersion(media, snapshot);
                return signedAccess(streamPath(mediaId, version), userId, version);
            }
            return externalAccess(media.videoUrl());
        }
        localResource(media.videoUrl());
        String version = sourceVersion(media);
        return signedAccess(streamPath(mediaId, version), userId, version);
    }

    public Resource openPlayback(String mediaId, String version, String credential) {
        MediaItem media = contentService.requirePublicMedia(mediaId);
        var snapshot = sourceResolver.remoteSnapshot(media.videoUrl());
        String expected = snapshot == null ? sourceVersion(media) : snapshotVersion(media, snapshot);
        if ((!isManagedSource(media.videoUrl()) && snapshot == null) || !expected.equals(version)) {
            throw new ResponseStatusException(HttpStatus.NOT_FOUND, "播放资源已变更");
        }
        PlaybackToken grant = requireGrant(credential, streamPath(mediaId, version));
        requireVipIfNeeded(media, grant.userId());
        return snapshot == null ? localResource(media.videoUrl()) : new FileSystemResource(snapshot);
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

    private String sourceVersion(MediaItem media) {
        return fingerprint(media.videoUrl() + "\n" + media.updatedAt());
    }

    private String snapshotVersion(MediaItem media, java.nio.file.Path snapshot) {
        return sourceVersion(media) + "-" + snapshot.getFileName().toString().substring(0, 64);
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
