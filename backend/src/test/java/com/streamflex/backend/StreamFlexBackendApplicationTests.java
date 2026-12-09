package com.streamflex.backend;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.ArrayList;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.greaterThan;
import static org.hamcrest.Matchers.hasItem;
import static org.hamcrest.Matchers.hasSize;
import static org.hamcrest.Matchers.not;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest(properties = "streamflex.storage.root-path=target/api-test-storage")
@AutoConfigureMockMvc
@ActiveProfiles("test")
@DirtiesContext(classMode = DirtiesContext.ClassMode.BEFORE_EACH_TEST_METHOD)
class StreamFlexBackendApplicationTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private JdbcTemplate jdbc;

    @Test
    void registerThenFetchCurrentUser() throws Exception {
        String response = mockMvc.perform(post("/api/auth/register")
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "nickname": "测试用户",
                      "email": "tester@streamflex.dev",
                      "password": "Pass12345",
                      "phone": "13900139000"
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.token").isNotEmpty())
            .andExpect(jsonPath("$.user.nickname").value("测试用户"))
            .andReturn()
            .getResponse()
            .getContentAsString();

        String token = readToken(response);

        mockMvc.perform(get("/api/auth/me")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.email").value("tester@streamflex.dev"));
    }

    @Test
    void duplicateEmailRegistrationReturnsReadableMessage() throws Exception {
        mockMvc.perform(post("/api/auth/register")
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "nickname": "重复用户",
                      "email": "explorer@streamflex.dev",
                      "password": "Pass12345",
                      "phone": "13900139000"
                    }
                    """))
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.message").value("该邮箱已注册"));
    }

    @Test
    void mediaCatalogSupportsPaginationAndFiltering() throws Exception {
        mockMvc.perform(get("/api/media")
                .queryParam("type", "movie")
                .queryParam("genre", "科幻")
                .queryParam("sort", "rating")
                .queryParam("page", "1")
                .queryParam("pageSize", "12"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.total", greaterThan(0)))
            .andExpect(jsonPath("$.page").value(1))
            .andExpect(jsonPath("$.pageSize").value(12))
            .andExpect(jsonPath("$.items[0].type").value("movie"))
            .andExpect(jsonPath("$.availableGenres", hasItem("科幻")));
    }

    @Test
    void sectionFeedSupportsPagination() throws Exception {
        mockMvc.perform(get("/api/sections/latest")
                .queryParam("page", "1")
                .queryParam("pageSize", "10"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.id").value("latest"))
            .andExpect(jsonPath("$.total", greaterThan(10)))
            .andExpect(jsonPath("$.pageSize").value(10))
            .andExpect(jsonPath("$.hasMore").value(true))
            .andExpect(jsonPath("$.items", hasSize(10)));
    }

    @Test
    void rankingsExposeTenEntriesPerColumn() throws Exception {
        mockMvc.perform(get("/api/rankings"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.overall", hasSize(10)))
            .andExpect(jsonPath("$.movies", hasSize(10)))
            .andExpect(jsonPath("$.series", hasSize(10)));
    }

    @Test
    void invalidSectionReturnsNotFound() throws Exception {
        mockMvc.perform(get("/api/sections/unknown"))
            .andExpect(status().isNotFound());
    }

    @Test
    void authenticatedUserCanCommentLikeUnlikeAndDeleteOwnComment() throws Exception {
        String token = loginDemoUser();

        String createdComment = mockMvc.perform(post("/api/media/movie-1/comments")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "content": "这是一条测试评论"
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.ownedByCurrentUser").value(true))
            .andReturn()
            .getResponse()
            .getContentAsString();

        String commentId = objectMapper.readTree(createdComment).get("id").asText();

        mockMvc.perform(post("/api/media/movie-1/comments/{commentId}/likes", commentId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.likedByMe").value(true))
            .andExpect(jsonPath("$.likeCount").value(1));

        mockMvc.perform(delete("/api/media/movie-1/comments/{commentId}/likes", commentId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.likedByMe").value(false))
            .andExpect(jsonPath("$.likeCount").value(0));

        mockMvc.perform(delete("/api/media/movie-1/comments/{commentId}", commentId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.message").value("评论已删除"));
    }

    @Test
    void userCannotDeleteOthersComment() throws Exception {
        String token = loginDemoUser();

        mockMvc.perform(delete("/api/media/movie-1/comments/comment-2")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isForbidden());
    }

    @Test
    void authenticatedUserCanToggleFavorites() throws Exception {
        String token = loginDemoUser();

        mockMvc.perform(post("/api/users/me/favorites/movie-3")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.favorited").value(true));

        mockMvc.perform(get("/api/users/me/favorites")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$[*].id", hasItem("movie-3")));

        mockMvc.perform(delete("/api/users/me/favorites/movie-3")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.favorited").value(false));
    }

    @Test
    void authenticatedUserCanUpdateProfile() throws Exception {
        String token = loginDemoUser();
        var png = new java.io.ByteArrayOutputStream();
        javax.imageio.ImageIO.write(new java.awt.image.BufferedImage(1, 1, java.awt.image.BufferedImage.TYPE_INT_RGB), "png", png);
        String avatarUrl = "data:image/png;base64," + java.util.Base64.getEncoder().encodeToString(png.toByteArray());

        var response = mockMvc.perform(put("/api/users/me/profile")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "nickname": "Avatar Tester",
                      "phone": "13900139000",
                      "avatarUrl": "%s"
                    }
                    """.formatted(avatarUrl)))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.nickname").value("Avatar Tester"))
            .andExpect(jsonPath("$.phone").value("13900139000"))
            .andExpect(jsonPath("$.avatarUrl").value(org.hamcrest.Matchers.startsWith("/uploads/posters/avatar-")))
            .andExpect(jsonPath("$.phoneMasked").value("139****9000"))
            .andReturn().getResponse();
        String storedAvatar = objectMapper.readTree(response.getContentAsString()).path("avatarUrl").asText();
        mockMvc.perform(get(storedAvatar)).andExpect(status().isOk())
            .andExpect(org.springframework.test.web.servlet.result.MockMvcResultMatchers.content().bytes(png.toByteArray()));
    }

    @Test
    void authenticatedUserCanSaveDeleteAndClearHistory() throws Exception {
        String token = loginDemoUser();

        mockMvc.perform(post("/api/users/me/history")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "mediaId": "movie-2",
                      "progressSeconds": 120,
                      "durationSeconds": 5400
                    }
                    """))
            .andExpect(status().isOk());

        mockMvc.perform(delete("/api/users/me/history/movie-2")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk());

        mockMvc.perform(delete("/api/users/me/history")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk());

        mockMvc.perform(get("/api/users/me/history")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$", hasSize(0)));
    }

    @Test
    void concurrentHistoryCreatesOneRowAndRewindLeavesOtherHistoryAndUserVersionUntouched() throws Exception {
        String token = loginDemoUser();
        Long version = jdbc.queryForObject("select version from users where id = ?", Long.class, "u-demo");
        var otherFilm = jdbc.queryForMap(
            "select * from watch_history where user_id = ? and media_id = ?", "u-demo", "movie-1");
        int attempts = 8;
        var start = new CountDownLatch(1);
        var workers = Executors.newFixedThreadPool(attempts);
        var writes = new ArrayList<Future<Void>>();
        try {
            for (int index = 0; index < attempts; index++) {
                int progress = 100 + index;
                writes.add(workers.submit(() -> {
                    start.await();
                    saveHistory(token, progress);
                    return null;
                }));
            }
            start.countDown();
            for (var write : writes) {
                write.get(15, TimeUnit.SECONDS);
            }
        } finally {
            workers.shutdownNow();
        }
        saveHistory(token, 25);

        assertEquals(1, jdbc.queryForObject(
            "select count(*) from watch_history where user_id = ? and media_id = ?",
            Integer.class, "u-demo", "movie-2"));
        assertEquals(25.0, jdbc.queryForObject(
            "select progress_seconds from watch_history where user_id = ? and media_id = ?",
            Double.class, "u-demo", "movie-2"));
        assertEquals(otherFilm, jdbc.queryForMap(
            "select * from watch_history where user_id = ? and media_id = ?", "u-demo", "movie-1"));
        assertEquals(version, jdbc.queryForObject("select version from users where id = ?", Long.class, "u-demo"));
    }

    private void saveHistory(String token, int progress) throws Exception {
        mockMvc.perform(post("/api/users/me/history")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {"mediaId":"movie-2","progressSeconds":%d,"durationSeconds":5400}
                    """.formatted(progress)))
            .andExpect(status().isOk());
    }

    @Test
    void authenticatedUserCanActivateVip() throws Exception {
        String token = loginDemoUser();

        mockMvc.perform(post("/api/users/me/vip/activate")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.vipActive").value(true));

        mockMvc.perform(get("/api/vip")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.vipActive").value(true))
            .andExpect(jsonPath("$.heroTitle", containsString("07")));
    }

    @Test
    void paymentOrderCreationIsIdempotentAndMockPaymentActivatesVip() throws Exception {
        String token = loginDemoUser();
        String requestBody = """
            {
              "planId": "pro-year"
            }
            """;

        String firstOrder = mockMvc.perform(post("/api/payments/orders")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .header("Idempotency-Key", "payment-test-key")
                .contentType(MediaType.APPLICATION_JSON)
                .content(requestBody))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("PENDING"))
            .andReturn()
            .getResponse()
            .getContentAsString();

        String secondOrder = mockMvc.perform(post("/api/payments/orders")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .header("Idempotency-Key", "payment-test-key")
                .contentType(MediaType.APPLICATION_JSON)
                .content(requestBody))
            .andExpect(status().isOk())
            .andReturn()
            .getResponse()
            .getContentAsString();

        String firstOrderId = objectMapper.readTree(firstOrder).get("id").asText();
        String secondOrderId = objectMapper.readTree(secondOrder).get("id").asText();
        org.junit.jupiter.api.Assertions.assertEquals(firstOrderId, secondOrderId);

        mockMvc.perform(post("/api/payments/orders/{orderId}/mock-pay", firstOrderId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("PAID"));

        mockMvc.perform(get("/api/auth/me")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.vipActive").value(true));
    }

    @Test
    void adminCanCreateDraftAndPublishMedia() throws Exception {
        String adminToken = loginAdmin();

        String createdResponse = mockMvc.perform(post("/api/admin/media")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content(adminMediaPayload("DRAFT")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("DRAFT"))
            .andReturn()
            .getResponse()
            .getContentAsString();

        String mediaId = objectMapper.readTree(createdResponse).get("id").asText();

        mockMvc.perform(get("/api/media/{mediaId}", mediaId))
            .andExpect(status().isNotFound());

        mockMvc.perform(get("/api/admin/media")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .queryParam("status", "DRAFT"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.items[*].id", hasItem(mediaId)));

        mockMvc.perform(put("/api/admin/media/{mediaId}", mediaId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content(adminMediaPayload("PUBLISHED")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("PUBLISHED"));

        mockMvc.perform(get("/api/media/{mediaId}", mediaId))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.media.id").value(mediaId));
    }

    @Test
    void adminCanHideCommentAndItDisappearsFromPublicList() throws Exception {
        String adminToken = loginAdmin();

        mockMvc.perform(put("/api/admin/comments/comment-1/status")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "status": "HIDDEN"
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("HIDDEN"));

        mockMvc.perform(get("/api/media/movie-1/comments"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$[*].id", not(hasItem("comment-1"))));
    }

    @Test
    void disabledUserCannotLoginAndExistingTokenLosesAccess() throws Exception {
        String userToken = loginDemoUser();
        String adminToken = loginAdmin();

        mockMvc.perform(put("/api/admin/users/u-demo/status")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "disabled": true
                    }
                    """))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.disabled").value(true));

        mockMvc.perform(post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "email": "explorer@streamflex.dev",
                      "password": "StreamFlex123!"
                    }
                    """))
            .andExpect(status().isForbidden());

        mockMvc.perform(get("/api/users/me/profile")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + userToken))
            .andExpect(status().isUnauthorized());
    }

    @Test
    void analyticsTrackViewsCompletionsAndDashboardTrend() throws Exception {
        String adminToken = loginAdmin();

        mockMvc.perform(post("/api/media/movie-1/views")
                .header("X-StreamFlex-Viewer", "viewer-a"))
            .andExpect(status().isOk());

        mockMvc.perform(post("/api/media/movie-1/views")
                .header("X-StreamFlex-Viewer", "viewer-b"))
            .andExpect(status().isOk());

        mockMvc.perform(post("/api/media/movie-1/completions"))
            .andExpect(status().isOk());

        mockMvc.perform(get("/api/admin/media/movie-1/analytics")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.runtimeViews").value(2))
            .andExpect(jsonPath("$.completionCount").value(1))
            .andExpect(jsonPath("$.trend7d", hasSize(7)))
            .andExpect(jsonPath("$.trend7d[6].views").value(2))
            .andExpect(jsonPath("$.trend7d[6].completions").value(1))
            .andExpect(jsonPath("$.trend7d[6].uniqueViewers").value(2));

        mockMvc.perform(get("/api/admin/dashboard")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.overview.viewsLast7Days").value(2))
            .andExpect(jsonPath("$.playTrend7d[6].views").value(2));
    }

    @Test
    void uploadEndpointsRejectInvalidFileTypes() throws Exception {
        String adminToken = loginAdmin();
        MockMultipartFile invalidPoster = new MockMultipartFile("file", "poster.txt", "text/plain", "bad".getBytes());
        MockMultipartFile invalidVideo = new MockMultipartFile("file", "video.txt", "text/plain", "bad".getBytes());

        mockMvc.perform(multipart("/api/admin/uploads/poster")
                .file(invalidPoster)
                .content(invalidPoster.getBytes())
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
            .andExpect(status().isBadRequest());

        mockMvc.perform(multipart("/api/admin/uploads/video")
                .file(invalidVideo)
                .content(invalidVideo.getBytes())
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
            .andExpect(status().isBadRequest());
    }

    @Test
    void multipartBodiesOnlyReachTheDesignatedAdminUploadRoutes() throws Exception {
        mockMvc.perform(post("/api/auth/login").contentType(MediaType.MULTIPART_FORM_DATA))
            .andExpect(status().isUnsupportedMediaType());
        mockMvc.perform(post("/api/admin/uploads/video/jobs").contentType(MediaType.MULTIPART_FORM_DATA))
            .andExpect(status().isUnauthorized());

        String admin = "Bearer " + loginAdmin();
        mockMvc.perform(post("/api/admin/uploads/video/preview")
                .header(HttpHeaders.AUTHORIZATION, admin)
                .contentType(MediaType.MULTIPART_FORM_DATA))
            .andExpect(status().isUnsupportedMediaType());
        mockMvc.perform(post("/api/admin/uploads/video/jobs")
                .header(HttpHeaders.AUTHORIZATION, admin)
                .contentType(MediaType.MULTIPART_FORM_DATA))
            .andExpect(status().is(411));
    }

    @Test
    void metricsAndInfoRequireAdministratorWhileHealthIsPublic() throws Exception {
        mockMvc.perform(get("/actuator/health"))
            .andExpect(status().isOk());
        mockMvc.perform(get("/actuator/info"))
            .andExpect(status().isUnauthorized());
        mockMvc.perform(get("/actuator/metrics"))
            .andExpect(status().isUnauthorized());
        mockMvc.perform(get("/actuator/metrics/jvm.memory.used")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + loginDemoUser()))
            .andExpect(status().isForbidden());

        String admin = "Bearer " + loginAdmin();
        mockMvc.perform(get("/actuator/info").header(HttpHeaders.AUTHORIZATION, admin))
            .andExpect(status().isOk());
        mockMvc.perform(get("/actuator/metrics").header(HttpHeaders.AUTHORIZATION, admin))
            .andExpect(status().isOk());
    }

    private String loginDemoUser() throws Exception {
        String response = mockMvc.perform(post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "email": "explorer@streamflex.dev",
                      "password": "StreamFlex123!"
                    }
                    """))
            .andExpect(status().isOk())
            .andReturn()
            .getResponse()
            .getContentAsString();

        return readToken(response);
    }

    private String loginAdmin() throws Exception {
        String response = mockMvc.perform(post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content("""
                    {
                      "email": "admin@streamflex.dev",
                      "password": "StreamFlexAdmin123!"
                    }
                    """))
            .andExpect(status().isOk())
            .andReturn()
            .getResponse()
            .getContentAsString();

        return readToken(response);
    }

    private String adminMediaPayload(String status) {
        return """
            {
              "type": "movie",
              "title": "Admin Test Media",
              "subtitle": "Draft workflow",
              "genres": ["Drama", "Sci-Fi"],
              "year": 2026,
              "region": "CN",
              "rating": 8.6,
              "duration": "01:48:00",
              "quality": "1080P",
              "vipOnly": false,
              "posterUrl": "/images/poster-cosmic.svg",
              "videoUrl": "/media/streamflex-demo.mp4",
              "description": "Media created from admin tests.",
              "tags": ["admin", "draft"],
              "status": "%s",
              "rankScore": 90,
              "publishedAt": "2026-03-30T12:00:00Z",
              "releaseDate": "2026-03-30",
              "badge": "测试",
              "creatorName": "QA Bot",
              "creatorFollowers": "100"
            }
            """.formatted(status);
    }

    private String readToken(String response) throws Exception {
        JsonNode jsonNode = objectMapper.readTree(response);
        return jsonNode.get("token").asText();
    }
}
