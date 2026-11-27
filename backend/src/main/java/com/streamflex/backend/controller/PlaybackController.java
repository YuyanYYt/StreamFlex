package com.streamflex.backend.controller;

import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.service.PlaybackService;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.validation.Valid;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Size;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.Resource;
import org.springframework.http.CacheControl;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.MediaTypeFactory;
import org.springframework.http.ResponseCookie;
import org.springframework.http.ResponseEntity;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.CookieValue;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RestController;

@RestController
public class PlaybackController {

    private static final String PLAYBACK_COOKIE = "streamflex_playback";
    private static final CacheControl PLAYBACK_CACHE = CacheControl.noStore().cachePrivate();

    private final PlaybackService playbackService;
    private final boolean secureCookie;

    public PlaybackController(
        PlaybackService playbackService,
        @Value("${streamflex.playback.secure-cookie:false}") boolean secureCookie
    ) {
        this.playbackService = playbackService;
        this.secureCookie = secureCookie;
    }

    @PostMapping("/api/media/{mediaId}/playback")
    public ResponseEntity<PlaybackView> playback(
        @PathVariable String mediaId,
        Authentication authentication,
        HttpServletRequest request
    ) {
        return issue(playbackService.issuePlayback(mediaId, userId(authentication)), request);
    }

    @GetMapping("/api/media/{mediaId}/stream/{version}")
    public ResponseEntity<Resource> stream(
        @PathVariable String mediaId,
        @PathVariable String version,
        @CookieValue(value = PLAYBACK_COOKIE, required = false) String credential
    ) {
        return video(playbackService.openPlayback(mediaId, version, credential));
    }

    @PostMapping("/api/admin/uploads/video/preview")
    public ResponseEntity<PlaybackView> preview(
        @Valid @RequestBody PreviewRequest preview,
        Authentication authentication,
        HttpServletRequest request
    ) {
        return issue(playbackService.issuePreview(preview.videoUrl().trim(), userId(authentication)), request);
    }

    @GetMapping("/api/media/preview/{sourceKey}/stream")
    public ResponseEntity<Resource> previewStream(
        @PathVariable String sourceKey,
        @CookieValue(value = PLAYBACK_COOKIE, required = false) String credential
    ) {
        return video(playbackService.openPreview(sourceKey, credential));
    }

    private ResponseEntity<PlaybackView> issue(PlaybackService.Access access, HttpServletRequest request) {
        ResponseEntity.BodyBuilder response = ResponseEntity.ok().cacheControl(PLAYBACK_CACHE);
        String url = access.url();
        if (access.token() != null) {
            url = request.getContextPath() + url;
            ResponseCookie cookie = ResponseCookie.from(PLAYBACK_COOKIE, access.token())
                .path(url)
                .maxAge(access.expiresInSeconds())
                .httpOnly(true)
                .secure(secureCookie || request.isSecure())
                .sameSite("Strict")
                .build();
            response.header(HttpHeaders.SET_COOKIE, cookie.toString());
        }
        return response.body(new PlaybackView(url, access.expiresInSeconds()));
    }

    private ResponseEntity<Resource> video(Resource source) {
        MediaType type = MediaTypeFactory.getMediaType(source)
            .filter(candidate -> "video".equals(candidate.getType()))
            .orElse(MediaType.APPLICATION_OCTET_STREAM);
        return ResponseEntity.ok().cacheControl(PLAYBACK_CACHE).contentType(type).body(source);
    }

    private String userId(Authentication authentication) {
        return authentication != null && authentication.getPrincipal() instanceof AuthenticatedUser user ? user.userId() : null;
    }

    public record PlaybackView(String url, long expiresInSeconds) {
    }

    public record PreviewRequest(@NotBlank @Size(max = 1000) String videoUrl) {
    }
}
