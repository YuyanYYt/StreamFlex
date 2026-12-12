package com.streamflex.backend;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.dto.AdminMediaUpsertRequest;
import com.streamflex.backend.model.SearchKeywordEntity;
import com.streamflex.backend.repository.SearchKeywordRepository;
import com.streamflex.backend.service.ContentService;
import java.util.List;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.web.servlet.MockMvc;

import static org.hamcrest.Matchers.greaterThan;
import static org.hamcrest.Matchers.hasItem;
import static org.hamcrest.Matchers.hasSize;
import static org.hamcrest.Matchers.not;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest(properties = {
    "spring.datasource.url=jdbc:h2:mem:streamflex-engagement;MODE=PostgreSQL;DB_CLOSE_DELAY=-1;DATABASE_TO_LOWER=TRUE"
})
@AutoConfigureMockMvc
@ActiveProfiles("test")
@DirtiesContext(classMode = DirtiesContext.ClassMode.BEFORE_EACH_TEST_METHOD)
class EngagementAndSearchTests {

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private SearchKeywordRepository historicalSearches;

    @Autowired
    private ContentService contentService;

    @Test
    void userCanLikeAndUnlikeAVideo() throws Exception {
        String token = login("explorer@streamflex.dev", "StreamFlex123!");

        mockMvc.perform(post("/api/media/movie-2/likes"))
            .andExpect(status().isUnauthorized());

        mockMvc.perform(post("/api/media/movie-2/likes").header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.liked").value(true))
            .andExpect(jsonPath("$.likeCount").value(1));
        // Liking twice is idempotent.
        mockMvc.perform(post("/api/media/movie-2/likes").header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(jsonPath("$.likeCount").value(1));

        mockMvc.perform(get("/api/media/movie-2").header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(jsonPath("$.liked").value(true))
            .andExpect(jsonPath("$.likeCount").value(1));
        mockMvc.perform(get("/api/media/movie-2"))
            .andExpect(jsonPath("$.liked").value(false))
            .andExpect(jsonPath("$.likeCount").value(1));

        mockMvc.perform(delete("/api/media/movie-2/likes").header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(jsonPath("$.liked").value(false))
            .andExpect(jsonPath("$.likeCount").value(0));
    }

    @Test
    void repliesJoinTheRootThreadAndFollowItsVisibilityAndDeletion() throws Exception {
        String token = login("explorer@streamflex.dev", "StreamFlex123!");
        String adminToken = login("admin@streamflex.dev", "StreamFlexAdmin123!");
        int before = commentCount("movie-3");

        String rootId = comment(token, "movie-3", "{\"content\":\"根评论\"}").get("id").asText();
        JsonNode reply = comment(token, "movie-3", "{\"content\":\"一级回复\",\"parentId\":\"" + rootId + "\"}");
        org.junit.jupiter.api.Assertions.assertEquals(rootId, reply.get("parentId").asText());
        org.junit.jupiter.api.Assertions.assertTrue(reply.get("replyToNickname").isNull());

        JsonNode nested = comment(
            token, "movie-3", "{\"content\":\"回复的回复\",\"parentId\":\"" + reply.get("id").asText() + "\"}"
        );
        org.junit.jupiter.api.Assertions.assertEquals(rootId, nested.get("parentId").asText());
        org.junit.jupiter.api.Assertions.assertFalse(nested.get("replyToNickname").isNull());

        org.junit.jupiter.api.Assertions.assertEquals(before + 3, commentCount("movie-3"));
        mockMvc.perform(get("/api/media/movie-3"))
            .andExpect(jsonPath("$.commentsCount").value(before + 3));

        mockMvc.perform(post("/api/media/movie-3/comments")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"content\":\"回复不存在的评论\",\"parentId\":\"comment-missing\"}"))
            .andExpect(status().isNotFound());

        // Hiding the root hides the whole thread from viewers.
        mockMvc.perform(put("/api/admin/comments/{commentId}/status", rootId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"status\":\"HIDDEN\"}"))
            .andExpect(status().isOk());
        org.junit.jupiter.api.Assertions.assertEquals(before, commentCount("movie-3"));

        mockMvc.perform(put("/api/admin/comments/{commentId}/status", rootId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"status\":\"VISIBLE\"}"))
            .andExpect(status().isOk());
        org.junit.jupiter.api.Assertions.assertEquals(before + 3, commentCount("movie-3"));

        // Deleting the root deletes its replies.
        mockMvc.perform(delete("/api/media/movie-3/comments/{commentId}", rootId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk());
        org.junit.jupiter.api.Assertions.assertEquals(before, commentCount("movie-3"));
    }

    @Test
    void hotSortPutsTheMostLikedCommentFirst() throws Exception {
        String token = login("explorer@streamflex.dev", "StreamFlex123!");
        String first = comment(token, "movie-4", "{\"content\":\"较早但被点赞\"}").get("id").asText();
        comment(token, "movie-4", "{\"content\":\"更新的评论\"}");
        // Give the earlier comment more likes than any seeded comment.
        for (String email : new String[] {"explorer@streamflex.dev", "admin@streamflex.dev"}) {
            String password = email.startsWith("admin") ? "StreamFlexAdmin123!" : "StreamFlex123!";
            mockMvc.perform(post("/api/media/movie-4/comments/{commentId}/likes", first)
                    .header(HttpHeaders.AUTHORIZATION, "Bearer " + login(email, password)))
                .andExpect(status().isOk());
        }

        JsonNode latest = objectMapper.readTree(mockMvc.perform(get("/api/media/movie-4/comments"))
            .andReturn().getResponse().getContentAsString());
        org.junit.jupiter.api.Assertions.assertNotEquals(first, latest.get(0).get("id").asText());

        JsonNode hot = objectMapper.readTree(mockMvc.perform(get("/api/media/movie-4/comments").queryParam("sort", "hot"))
            .andReturn().getResponse().getContentAsString());
        int topLikes = hot.get(0).get("likeCount").asInt();
        for (JsonNode item : hot) {
            org.junit.jupiter.api.Assertions.assertTrue(item.get("likeCount").asInt() <= topLikes);
        }
    }

    @Test
    void searchSuggestionsMatchTitlesWithoutRecordingOrPublishingQueries() throws Exception {
        var legacy = new SearchKeywordEntity("旧版个人搜索词");
        legacy.hit();
        historicalSearches.saveAndFlush(legacy);

        mockMvc.perform(get("/api/search/suggestions").queryParam("q", "星际"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.suggestions[0].kind").value("media"))
            .andExpect(jsonPath("$.suggestions[0].text").value("星际漫游者"))
            .andExpect(jsonPath("$.suggestions[0].mediaId").value("movie-1"))
            .andExpect(jsonPath("$.hotKeywords", not(hasItem("旧版个人搜索词"))));

        for (String query : List.of("深海纪录片", "旧版个人搜索词", "深海纪录片", "《星际漫游者》")) {
            mockMvc.perform(get("/api/media").queryParam("keyword", query)).andExpect(status().isOk());
        }
        assertEquals(1L, historicalSearches.count());
        assertEquals(1L, historicalSearches.findById(legacy.getKeyword()).orElseThrow().getHits());
        mockMvc.perform(get("/api/search/suggestions"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.suggestions", hasSize(0)))
            .andExpect(jsonPath("$.hotKeywords", hasSize(6)))
            .andExpect(jsonPath("$.hotKeywords", not(hasItem("旧版个人搜索词"))))
            .andExpect(jsonPath("$.hotKeywords", not(hasItem("《星际漫游者》"))))
            .andExpect(jsonPath("$.hotKeywords", not(hasItem("深海纪录片"))));
    }

    @Test
    void popularTitlesRespectPublicationRankAndDuplicateTitles() throws Exception {
        contentService.createMedia(rankedFilm("待发布影片", "DRAFT", 500, false));
        contentService.createMedia(rankedFilm("重复片名", "PUBLISHED", 400, false));
        contentService.createMedia(rankedFilm("重复片名", "PUBLISHED", 300, false));
        var featured = contentService.createMedia(rankedFilm("公开会员片名", "PUBLISHED", 200, true));

        mockMvc.perform(get("/api/search/suggestions"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.hotKeywords[0]").value("重复片名"))
            .andExpect(jsonPath("$.hotKeywords[1]").value("公开会员片名"))
            .andExpect(jsonPath("$.hotKeywords", not(hasItem("待发布影片"))));

        contentService.updateMedia(featured.id(), rankedFilm("公开会员片名", "HIDDEN", 200, true));
        mockMvc.perform(get("/api/search/suggestions"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.hotKeywords", not(hasItem("公开会员片名"))));
    }

    private AdminMediaUpsertRequest rankedFilm(String title, String status, double rank, boolean vipOnly) {
        return new AdminMediaUpsertRequest(
            "movie", title, "", List.of("纪录片"), 2026, "中国大陆", 8, "00:30", "1080P",
            vipOnly, "/images/poster-cosmic.svg", "/media/demo.mp4", "测试影片", List.of(), status,
            rank, "2026-11-01", "2026-11-01", "", "", ""
        );
    }

    @Test
    void catalogSearchMatchesGenreWithTypeAndBookTitleMarks() throws Exception {
        mockMvc.perform(get("/api/media").queryParam("keyword", "悬疑电影"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.total", greaterThan(0)))
            .andExpect(jsonPath("$.items[0].type").value("movie"));
        mockMvc.perform(get("/api/media").queryParam("keyword", "《星际漫游者》"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.items[0].id").value("movie-1"));
        mockMvc.perform(get("/api/media").queryParam("keyword", "电视剧"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.total", greaterThan(0)))
            .andExpect(jsonPath("$.items[0].type").value("series"));
    }

    @Test
    void homepageAssistantReturnsOnlyCatalogTitlesWithMatchingCards() throws Exception {
        mockMvc.perform(post("/api/assistant/chat").contentType(MediaType.APPLICATION_JSON)
                .content("{\"messages\":[{\"role\":\"user\",\"content\":\"《星际漫游者》在片库里吗？给我播放入口。\"}]}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.reply", org.hamcrest.Matchers.containsString("《星际漫游者》")))
            .andExpect(jsonPath("$.recommendations", hasSize(1)))
            .andExpect(jsonPath("$.recommendations[0].id").value("movie-1"));
        var response = mockMvc.perform(post("/api/assistant/chat").contentType(MediaType.APPLICATION_JSON)
                .content("{\"messages\":[{\"role\":\"user\",\"content\":\"推荐三部悬疑推理电影，优先免费，每部给一个可点击的播放入口。\"}]}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.recommendations", hasSize(3)))
            .andReturn().getResponse().getContentAsString();
        JsonNode result = objectMapper.readTree(response);
        boolean sawVip = false;
        for (JsonNode card : result.get("recommendations")) {
            org.junit.jupiter.api.Assertions.assertTrue(result.get("reply").asText().contains("《" + card.get("title").asText() + "》"));
            if (!card.get("vipOnly").asBoolean()) {
                org.junit.jupiter.api.Assertions.assertFalse(sawVip);
            }
            sawVip |= card.get("vipOnly").asBoolean();
            org.junit.jupiter.api.Assertions.assertEquals("movie", card.get("type").asText());
        }
        mockMvc.perform(post("/api/assistant/chat").contentType(MediaType.APPLICATION_JSON)
                .content("{\"messages\":[{\"role\":\"user\",\"content\":\"《这部虚构片名没有上架》在片库吗？\"}]}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.recommendations", hasSize(0)));
        mockMvc.perform(post("/api/assistant/chat").contentType(MediaType.APPLICATION_JSON)
                .content("{\"messages\":[{\"role\":\"user\",\"content\":\"帮我推荐今晚适合看的内容\"}]}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.recommendations", hasSize(3)));
    }

    @Test
    void detailExposesResumePositionAndAiFeaturesDegradeWithoutKnowledge() throws Exception {
        String token = login("explorer@streamflex.dev", "StreamFlex123!");
        mockMvc.perform(post("/api/users/me/history")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"mediaId\":\"movie-5\",\"progressSeconds\":125,\"durationSeconds\":600}"))
            .andExpect(status().isOk());

        mockMvc.perform(get("/api/media/movie-5").header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(jsonPath("$.resumeSeconds").value(125.0));
        mockMvc.perform(get("/api/media/movie-5"))
            .andExpect(jsonPath("$.resumeSeconds").value(0.0));

        mockMvc.perform(get("/api/media/movie-5/outline"))
            .andExpect(status().isForbidden());
        mockMvc.perform(get("/api/media/movie-1/outline"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.ready").value(false))
            .andExpect(jsonPath("$.chapters", hasSize(0)));

        mockMvc.perform(get("/api/search/semantic").queryParam("q", "太空冒险"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.available").value(false))
            .andExpect(jsonPath("$.items", hasSize(0)));
    }

    private JsonNode comment(String token, String mediaId, String body) throws Exception {
        return objectMapper.readTree(mockMvc.perform(post("/api/media/{mediaId}/comments", mediaId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON)
                .content(body))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString());
    }

    private int commentCount(String mediaId) throws Exception {
        return objectMapper.readTree(mockMvc.perform(get("/api/media/{mediaId}/comments", mediaId))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString()).size();
    }

    private String login(String email, String password) throws Exception {
        String response = mockMvc.perform(post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\":\"" + email + "\",\"password\":\"" + password + "\"}"))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString();
        return objectMapper.readTree(response).get("token").asText();
    }
}
