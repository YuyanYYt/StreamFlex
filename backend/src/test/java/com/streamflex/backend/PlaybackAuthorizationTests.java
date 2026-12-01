package com.streamflex.backend;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.dto.AdminMediaUpsertRequest;
import com.streamflex.backend.security.TokenService;
import com.streamflex.backend.service.ContentService;
import com.streamflex.backend.service.UserService;
import jakarta.servlet.http.Cookie;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.Arrays;
import java.util.List;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.MvcResult;

import static org.hamcrest.Matchers.containsString;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.head;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest(properties = {
    "spring.datasource.url=jdbc:h2:mem:streamflex-playback;MODE=PostgreSQL;DB_CLOSE_DELAY=-1;DATABASE_TO_LOWER=TRUE",
    "streamflex.storage.root-path=target/playback-test-storage",
    "streamflex.playback.secure-cookie=true"
})
@AutoConfigureMockMvc
@ActiveProfiles("test")
@DirtiesContext(classMode = DirtiesContext.ClassMode.BEFORE_EACH_TEST_METHOD)
class PlaybackAuthorizationTests {

    private static final String UPLOAD = "/uploads/videos/fixture.mp4";
    private static final String DEMO = "/media/streamflex-demo.mp4";
    private static final String EXTERNAL = "https://example.test/fixture.mp4";
    private static final byte[] VIDEO = { 10, 20, 30, 40, 50, 60, 70, 80 };

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper mapper;

    @Autowired
    private ContentService contentService;

    @Autowired
    private UserService userService;

    @Autowired
    private TokenService tokenService;

    @Autowired
    private JdbcTemplate jdbc;

    @BeforeEach
    void writeFixture() throws Exception {
        Files.write(Path.of("target/playback-test-storage/videos/fixture.mp4"), VIDEO);
        Files.write(Path.of("target/playback-test-storage/videos/replacement.mp4"), VIDEO);
        Files.write(Path.of("target/playback-test-storage/posters/fixture.png"), new byte[] { 1, 2, 3 });
    }

    @Test
    void remotePlaybackBindsTheDownloadedVersionAndRejectsAReplacedSnapshot() throws Exception {
        String url = "https://example.test/" + java.util.UUID.randomUUID() + ".mp4";
        var hash = java.security.MessageDigest.getInstance("SHA-256");
        String key = java.util.HexFormat.of().formatHex(hash.digest(url.getBytes(java.nio.charset.StandardCharsets.UTF_8)));
        Path cache = Files.createDirectories(Path.of("target/playback-test-storage/story-sources",key));
        String digest = java.util.HexFormat.of().formatHex(hash.digest(VIDEO));
        Files.write(cache.resolve(digest + ".mp4"), VIDEO);
        Path marker = cache.resolve("source.json");
        Files.writeString(marker, "{\"digest\":\"" + digest + "\"}");
        String free = create(url,false,"PUBLISHED");
        Grant grant = issue(free,"");
        assertTrue(grant.url().endsWith("-" + digest));
        mockMvc.perform(get(grant.url()).cookie(grant.cookie())).andExpect(content().bytes(VIDEO));
        String next = "b".repeat(64);
        Files.write(cache.resolve(next+".mp4"),new byte[]{9});
        Files.writeString(marker, "{\"digest\":\"" + next + "\"}");
        mockMvc.perform(get(grant.url()).cookie(grant.cookie())).andExpect(status().isNotFound());
    }

    @Test
    void visitorCanStreamFreeMediaAndSeekWithoutExposingTheUploadPath() throws Exception {
        String free = create(UPLOAD, false, "PUBLISHED");
        mockMvc.perform(get("/api/media/{id}", free))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.locked").value(false))
            .andExpect(jsonPath("$.media.videoUrl").doesNotExist())
            .andExpect(jsonPath("$.playbackRevision").isNotEmpty());
        mockMvc.perform(get("/api/media"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.items[*].videoUrl").isEmpty());
        mockMvc.perform(get(UPLOAD)).andExpect(status().isUnauthorized());
        mockMvc.perform(get(DEMO)).andExpect(status().isOk());
        mockMvc.perform(get("/uploads/posters/fixture.png")).andExpect(status().isOk());

        Grant grant = issue(free, "");
        mockMvc.perform(get(grant.url())).andExpect(status().isForbidden());
        mockMvc.perform(get(grant.url()).cookie(grant.cookie()))
            .andExpect(status().isOk())
            .andExpect(header().string(HttpHeaders.ACCEPT_RANGES, "bytes"))
            .andExpect(header().string(HttpHeaders.CACHE_CONTROL, containsString("no-store")))
            .andExpect(content().contentType("video/mp4"))
            .andExpect(content().bytes(VIDEO));
        mockMvc.perform(get(grant.url()).cookie(grant.cookie()).header(HttpHeaders.RANGE, "bytes=2-5"))
            .andExpect(status().isPartialContent())
            .andExpect(header().string(HttpHeaders.CONTENT_RANGE, "bytes 2-5/8"))
            .andExpect(content().bytes(Arrays.copyOfRange(VIDEO, 2, 6)));
        mockMvc.perform(head(grant.url()).cookie(grant.cookie()))
            .andExpect(status().isOk())
            .andExpect(header().longValue(HttpHeaders.CONTENT_LENGTH, VIDEO.length));
        mockMvc.perform(get(grant.url()).cookie(grant.cookie()).header(HttpHeaders.RANGE, "bytes=12-"))
            .andExpect(status().isRequestedRangeNotSatisfiable());
    }

    @Test
    void vipStreamRechecksMembershipAndRejectsExpiredOrMismatchedCredentials() throws Exception {
        String vip = create(UPLOAD, true, "PUBLISHED");
        String other = create(DEMO, true, "PUBLISHED");
        JsonNode viewer = register();
        String userId = viewer.path("user").path("id").asText();
        String token = viewer.path("token").asText();
        mockMvc.perform(get("/api/media/{id}", vip)).andExpect(jsonPath("$.locked").value(true));
        mockMvc.perform(post("/api/media/{id}/playback", vip)).andExpect(status().isForbidden());
        mockMvc.perform(post("/api/media/{id}/playback", vip).header(HttpHeaders.AUTHORIZATION, bearer(token)))
            .andExpect(status().isForbidden());
        userService.updateVipStatus(userId, true);

        Grant grant = issue(vip, token);
        Grant otherGrant = issue(other, token);
        mockMvc.perform(get(grant.url()).cookie(grant.cookie()).header(HttpHeaders.RANGE, "bytes=0-1"))
            .andExpect(status().isPartialContent());
        mockMvc.perform(get(grant.url()).cookie(otherGrant.cookie())).andExpect(status().isForbidden());
        mockMvc.perform(get(grant.url()).cookie(new Cookie(grant.cookie().getName(), token)))
            .andExpect(status().isForbidden());
        mockMvc.perform(get("/api/auth/me").header(HttpHeaders.AUTHORIZATION, bearer(grant.cookie().getValue())))
            .andExpect(status().isUnauthorized());

        String expired = tokenService.generatePlaybackToken(userId, grant.url(), "fixture", Instant.now().minusSeconds(10));
        mockMvc.perform(get(grant.url()).cookie(new Cookie(grant.cookie().getName(), expired)))
            .andExpect(status().isForbidden());
        assertEquals(1, jdbc.update(
            "update users set vip_expire_at = ? where id = ?", LocalDate.now(ZoneOffset.UTC).minusDays(1), userId
        ));
        mockMvc.perform(get(grant.url()).cookie(grant.cookie())).andExpect(status().isForbidden());
        mockMvc.perform(post("/api/media/{id}/playback", vip).header(HttpHeaders.AUTHORIZATION, bearer(token)))
            .andExpect(status().isForbidden());

        userService.updateVipStatus(userId, true);
        Grant renewed = issue(vip, token);
        userService.updateVipStatus(userId, false);
        mockMvc.perform(get(renewed.url()).cookie(renewed.cookie())).andExpect(status().isForbidden());
    }

    @Test
    void aSharedUploadCannotRetainGuestAccessAfterBecomingRestricted() throws Exception {
        String free = create(UPLOAD, false, "PUBLISHED");
        Grant old = issue(free, "");
        String alias = create(UPLOAD, true, "DRAFT");
        String admin = loginAdmin();
        mockMvc.perform(put("/api/admin/media/{id}", alias).header(HttpHeaders.AUTHORIZATION, bearer(admin))
                .contentType(MediaType.APPLICATION_JSON).content(mapper.writeValueAsString(media(UPLOAD, true, "PUBLISHED"))))
            .andExpect(status().isConflict());
        mockMvc.perform(get(old.url()).cookie(old.cookie())).andExpect(status().isOk());

        // Existing records could predate the publication rule.
        assertEquals(1, jdbc.update("update media_items set status = ? where id = ?", "PUBLISHED", alias));
        mockMvc.perform(get(old.url()).cookie(old.cookie())).andExpect(status().isForbidden());
        mockMvc.perform(post("/api/media/{id}/playback", free)).andExpect(status().isForbidden());
    }

    @Test
    void draftAndHiddenPlaybackAreDeniedAndOldGrantsCannotReadReplacementSources() throws Exception {
        String admin = loginAdmin();
        String draft = create(UPLOAD, true, "DRAFT");
        mockMvc.perform(post("/api/media/{id}/playback", draft).header(HttpHeaders.AUTHORIZATION, bearer(admin)))
            .andExpect(status().isNotFound());

        String mediaId = create(UPLOAD, true, "PUBLISHED");
        Grant old = issue(mediaId, admin);
        updateMedia(mediaId, UPLOAD, "HIDDEN", admin);
        mockMvc.perform(get(old.url()).cookie(old.cookie())).andExpect(status().isNotFound());
        mockMvc.perform(post("/api/media/{id}/playback", mediaId).header(HttpHeaders.AUTHORIZATION, bearer(admin)))
            .andExpect(status().isNotFound());

        updateMedia(mediaId, UPLOAD, "PUBLISHED", admin);
        mockMvc.perform(get(old.url()).cookie(old.cookie())).andExpect(status().isNotFound());
        Grant republished = issue(mediaId, admin);
        updateMedia(mediaId, DEMO, "PUBLISHED", admin);
        mockMvc.perform(get(republished.url()).cookie(republished.cookie())).andExpect(status().isNotFound());
        Grant replacement = issue(mediaId, admin);
        mockMvc.perform(get(replacement.url()).cookie(replacement.cookie()).header(HttpHeaders.RANGE, "bytes=0-1"))
            .andExpect(status().isPartialContent());
    }

    @Test
    void adminPreviewIsSeparatelyAuthorizedAndExternalSourcesFollowThePublicationPolicy() throws Exception {
        String viewer = register().path("token").asText();
        String admin = loginAdmin();
        String previewBody = mapper.writeValueAsString(new Preview(UPLOAD));
        mockMvc.perform(post("/api/admin/uploads/video/preview")
                .header(HttpHeaders.AUTHORIZATION, bearer(viewer))
                .contentType(MediaType.APPLICATION_JSON).content(previewBody))
            .andExpect(status().isForbidden());
        Grant preview = grant(mockMvc.perform(post("/api/admin/uploads/video/preview")
                .header(HttpHeaders.AUTHORIZATION, bearer(admin))
                .contentType(MediaType.APPLICATION_JSON).content(previewBody))
            .andExpect(status().isOk())
            .andReturn());
        mockMvc.perform(get(preview.url())).andExpect(status().isForbidden());
        mockMvc.perform(get(preview.url()).cookie(preview.cookie()).header(HttpHeaders.RANGE, "bytes=1-3"))
            .andExpect(status().isPartialContent())
            .andExpect(content().bytes(Arrays.copyOfRange(VIDEO, 1, 4)));
        mockMvc.perform(get(UPLOAD).header(HttpHeaders.AUTHORIZATION, bearer(admin))).andExpect(status().isForbidden());

        String freeExternal = create(EXTERNAL, false, "PUBLISHED");
        mockMvc.perform(post("/api/media/{id}/playback", freeExternal))
            .andExpect(status().isOk())
            .andExpect(header().doesNotExist(HttpHeaders.SET_COOKIE))
            .andExpect(jsonPath("$.url").value(EXTERNAL));
        String legacyVipExternal = create(EXTERNAL, true, "PUBLISHED");
        mockMvc.perform(post("/api/media/{id}/playback", legacyVipExternal)
                .header(HttpHeaders.AUTHORIZATION, bearer(admin)))
            .andExpect(status().isConflict());
        mockMvc.perform(post("/api/admin/media").header(HttpHeaders.AUTHORIZATION, bearer(admin))
                .contentType(MediaType.APPLICATION_JSON).content(mapper.writeValueAsString(media(EXTERNAL, true, "PUBLISHED"))))
            .andExpect(status().isBadRequest());

        assertEquals(1, jdbc.update("update users set admin = false where id = ?", "u-admin"));
        mockMvc.perform(get(preview.url()).cookie(preview.cookie())).andExpect(status().isForbidden());
    }

    private String create(String source, boolean vip, String publication) {
        return contentService.createMedia(media(source, vip, publication)).id();
    }

    private AdminMediaUpsertRequest media(String source, boolean vip, String publication) {
        return new AdminMediaUpsertRequest(
            "movie", "Playback fixture", "", List.of("纪录片"), 2026, "CN", 8, "00:30", "1080P",
            vip, "/images/poster-cosmic.svg", source, "Synthetic playback fixture", List.of(), publication,
            50, "2026-11-01", "2026-11-01", "", "", ""
        );
    }

    private void updateMedia(String id, String source, String publication, String admin) throws Exception {
        mockMvc.perform(put("/api/admin/media/{id}", id).header(HttpHeaders.AUTHORIZATION, bearer(admin))
                .contentType(MediaType.APPLICATION_JSON).content(mapper.writeValueAsString(media(source, true, publication))))
            .andExpect(status().isOk());
    }

    private Grant issue(String mediaId, String token) throws Exception {
        var request = post("/api/media/{id}/playback", mediaId);
        if (!token.isBlank()) {
            request.header(HttpHeaders.AUTHORIZATION, bearer(token));
        }
        return grant(mockMvc.perform(request).andExpect(status().isOk()).andReturn());
    }

    private Grant grant(MvcResult result) throws Exception {
        String url = mapper.readTree(result.getResponse().getContentAsString()).path("url").asText();
        Cookie cookie = result.getResponse().getCookie("streamflex_playback");
        assertNotNull(cookie);
        assertTrue(cookie.isHttpOnly());
        assertTrue(cookie.getSecure());
        assertEquals(url, cookie.getPath());
        assertEquals(300, cookie.getMaxAge());
        assertEquals("Strict", cookie.getAttribute("SameSite"));
        assertTrue(result.getResponse().getHeader(HttpHeaders.CACHE_CONTROL).contains("no-store"));
        return new Grant(url, cookie);
    }

    private JsonNode register() throws Exception {
        return auth("/api/auth/register",
            "{\"nickname\":\"Playback viewer\",\"email\":\"playback-viewer@example.test\",\"password\":\"FixturePassword123!\"}");
    }

    private String loginAdmin() throws Exception {
        return auth("/api/auth/login", "{\"email\":\"admin@streamflex.dev\",\"password\":\"StreamFlexAdmin123!\"}")
            .path("token").asText();
    }

    private JsonNode auth(String path, String body) throws Exception {
        return mapper.readTree(mockMvc.perform(post(path).contentType(MediaType.APPLICATION_JSON).content(body))
            .andExpect(status().isOk()).andReturn().getResponse().getContentAsString());
    }

    private String bearer(String token) {
        return "Bearer " + token;
    }

    private record Grant(String url, Cookie cookie) {
    }

    private record Preview(String videoUrl) {
    }
}
