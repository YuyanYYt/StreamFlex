package com.streamflex.backend;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.AiCitation;
import com.streamflex.backend.model.KnowledgeChunkEntity;
import com.streamflex.backend.model.KnowledgeDocumentEntity;
import com.streamflex.backend.repository.KnowledgeChunkRepository;
import com.streamflex.backend.repository.KnowledgeDocumentRepository;
import com.streamflex.backend.service.AiAgentClient;
import com.streamflex.backend.service.RagKnowledgeService;
import com.streamflex.backend.service.RedisSupportService;
import com.sun.net.httpserver.HttpServer;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.util.List;
import java.util.Optional;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;

import static org.hamcrest.Matchers.containsInAnyOrder;
import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.not;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.startsWith;
import static org.mockito.Mockito.lenient;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.delete;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest(properties = {
    "spring.datasource.url=jdbc:h2:mem:streamflex-rag-publication;MODE=PostgreSQL;DB_CLOSE_DELAY=-1;DATABASE_TO_LOWER=TRUE",
    "streamflex.ai.enabled=true"
})
@AutoConfigureMockMvc
@ActiveProfiles("test")
@DirtiesContext(classMode = DirtiesContext.ClassMode.BEFORE_EACH_TEST_METHOD)
class RagPublicationTests {

    private static final String QUERY = "共享内容";
    private static final String PUBLIC_EVIDENCE = "PUBLIC-FIXTURE-EVIDENCE";
    private static final String TARGET_EVIDENCE = "TARGET-FIXTURE-EVIDENCE";
    private static final String VECTOR_MODEL = "fixture-vector-model";

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @Autowired
    private KnowledgeDocumentRepository documents;

    @Autowired
    private KnowledgeChunkRepository chunks;

    @Autowired
    private RagKnowledgeService ragKnowledge;

    @Autowired
    private JdbcTemplate jdbc;

    @MockitoBean
    private AiAgentClient agent;

    @MockitoBean
    private RedisSupportService redis;

    @org.junit.jupiter.api.BeforeEach
    void keepFixtureIndexingIndependentOfThePublishedTestDocuments() {
        when(agent.submitStoryIndexJob(any())).thenAnswer(call -> {
            AiAgentClient.AgentStoryIndexRequest request = call.getArgument(0);
            return new AiAgentClient.AgentIndexJobResponse(request.clientJobId(), "QUEUED", "QUEUED", 0, "", "", null);
        });
        when(agent.getStoryIndexJob(anyString())).thenAnswer(call ->
            new AiAgentClient.AgentIndexJobResponse(call.getArgument(0), "FAILED", "FAILED", 0, "", "fixture", null));
    }

    @Test
    void explicitTimestampUsesOnlyCoveringEvidenceFromTheCurrentVideo() throws Exception {
        String token = loginAdmin();
        String mediaId = createMedia(token, "timed-fixture", "PUBLISHED");
        String otherMediaId = createMedia(token, "other-fixture", "PUBLISHED");
        index(mediaId, "COVERING-FIXTURE", "[0.8,0.6]", 240, 118, 177);
        index(otherMediaId, "OTHER-MEDIA-FIXTURE", "[1.0,0.0]", 240, 118, 177);
        var far = new KnowledgeChunkEntity(
            "far-window", "test-" + mediaId, 1, 180, 240, "Later shot", "LATER-FIXTURE", "[1.0,0.0]",
            VECTOR_MODEL, 2, RagKnowledgeService.CHUNK_SEGMENT, "[]"
        );
        far.bindToMedia(mediaId);
        chunks.saveAndFlush(far);

        when(agent.storyChat(any())).thenAnswer(call -> {
            AiAgentClient.AgentStoryRequest request = call.getArgument(0);
            assertEquals(mediaId, request.mediaId());
            assertEquals("https://example.test/timed-fixture.mp4", request.videoUrl());
            int anchor = request.anchorSeconds();
            if (anchor > 240) {
                return new AiAgentClient.AgentStoryResponse("超出本视频时长", "fixture-story", List.of());
            }
            return new AiAgentClient.AgentStoryResponse("回看 " + anchor, "fixture-story",
                List.of(new AiCitation(118, 177, "原片证据 E1", 0)));
        });
        for (String question : List.of("视频2分钟讲了什么", "02:00 附近讲了什么？", "2分半那段讲了什么？")) {
            var context = ragKnowledge.buildStoryEvidence(mediaId, question, 8).context();
            assertTrue(context.contains("COVERING-FIXTURE"));
            assertTrue(!context.contains("LATER-FIXTURE") && !context.contains("OTHER-MEDIA-FIXTURE"));
            mockMvc.perform(post("/api/story-ai/chat")
                    .contentType(MediaType.APPLICATION_JSON)
                    .content(chatBody(mediaId, question)))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.reply").value(question.contains("半") ? "回看 150" : "回看 120"))
                .andExpect(jsonPath("$.citations.length()").value(1))
                .andExpect(jsonPath("$.citations[0].startSeconds").value(118.0));
        }
        mockMvc.perform(post("/api/story-ai/chat")
                .contentType(MediaType.APPLICATION_JSON)
                .content(chatBody(mediaId, "视频 05:00 附近讲了什么？")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.reply", containsString("超出本视频时长")))
            .andExpect(jsonPath("$.citations").isEmpty());
        var payload = objectMapper.createObjectNode();
        payload.put("mediaId", mediaId).put("anchorSeconds", 42);
        var messages = payload.putArray("messages");
        messages.addObject().put("role", "user").put("content", "这一幕在做什么？");
        mockMvc.perform(post("/api/story-ai/chat").contentType(MediaType.APPLICATION_JSON).content(payload.toString()))
            .andExpect(status().isOk()).andExpect(jsonPath("$.reply").value("回看 42"));
        messages.addObject().put("role", "assistant").put("content", "答复");
        mockMvc.perform(post("/api/story-ai/chat").contentType(MediaType.APPLICATION_JSON).content(payload.toString()))
            .andExpect(status().isBadRequest());
        verify(agent, never()).vectorize(anyList());
    }

    @ParameterizedTest(name = "legacy Redis results present: {0}")
    @ValueSource(booleans = {true, false})
    void publicAiUsesCommittedPublicationAndIgnoresLegacyResults(boolean legacyResultsPresent) throws Exception {
        when(agent.vectorize(anyList())).thenReturn(
            new AiAgentClient.AgentVectorizeResponse(List.of(List.of(1.0, 0.0)), VECTOR_MODEL, 2)
        );
        when(agent.chat(anyString(), anyList())).thenAnswer(call ->
            new AiAgentClient.AgentChatResponse(call.getArgument(0), "fixture-chat")
        );
        when(agent.storyChat(any())).thenAnswer(call -> {
            AiAgentClient.AgentStoryRequest request = call.getArgument(0);
            assertEquals(null, request.anchorSeconds());
            return new AiAgentClient.AgentStoryResponse(request.videoUrl(), "fixture-story",
                List.of(new AiCitation(12, 24, "原片证据 E1", 0)));
        });
        when(agent.recommend(any())).thenAnswer(call -> {
            AiAgentClient.AgentRecommendationRequest request = call.getArgument(0);
            return new AiAgentClient.AgentRecommendationResponse(
                request.candidates().stream().map(AiAgentClient.AgentRecommendationCandidate::id).toList(),
                request.candidates().stream().map(AiAgentClient.AgentRecommendationCandidate::description)
                    .reduce("", (left, right) -> left + right),
                "fixture-recommend"
            );
        });

        String token = loginAdmin();
        String alwaysPublic = createMedia(token, "control", "PUBLISHED");
        String target = createMedia(token, "target", "DRAFT");
        index(alwaysPublic, PUBLIC_EVIDENCE, "[0.8,0.6]");
        index(target, TARGET_EVIDENCE, "[1.0,0.0]");

        assertOnlyPublic(token, alwaysPublic);
        assertEquals(alwaysPublic, ragKnowledge.retrieve(QUERY, 1).get(0).mediaId());

        updateStatus(token, target, "PUBLISHED");
        assertBothPublic(token, alwaysPublic, target);
        var publishedRecommendation = mockMvc.perform(recommend(token))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString();
        if (legacyResultsPresent) {
            String publishedEvidence = objectMapper.writeValueAsString(ragKnowledge.retrieve(QUERY, 30));
            lenient().when(redis.get(startsWith("rag:recommendation:"))).thenReturn(Optional.of(publishedRecommendation));
            lenient().when(redis.get(startsWith("rag:result:"))).thenReturn(Optional.of(publishedEvidence));
        }

        mockMvc.perform(post("/api/story-ai/chat")
                .contentType(MediaType.APPLICATION_JSON)
                .content(chatBody(target)))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.reply").value("https://example.test/target.mp4"))
            .andExpect(jsonPath("$.citations[0].startSeconds").value(12.0));

        updateStatus(token, target, "HIDDEN");
        assertOnlyPublic(token, alwaysPublic);
        assertTrue(documents.findByMediaId(target).isPresent());
        assertTargetUnavailable(target);

        updateStatus(token, target, "PUBLISHED");
        assertBothPublic(token, alwaysPublic, target);

        // Model a committed change from a second writer without refreshing this process's catalog cache.
        assertEquals(1, jdbc.update("update media_items set status = ? where id = ?", "HIDDEN", target));
        assertOnlyPublic(token, alwaysPublic);
        assertTargetUnavailable(target);

        mockMvc.perform(delete("/api/admin/media/{id}", target).header(HttpHeaders.AUTHORIZATION, token))
            .andExpect(status().isOk());
        assertTrue(documents.findByMediaId(target).isEmpty());
        assertOnlyPublic(token, alwaysPublic);
        verify(redis, never()).get(startsWith("rag:"));
    }

    @Test
    void storyChatChecksPlaybackRightsBeforePreparingAnyEvidence() throws Exception {
        String id = createMedia(loginAdmin(), "locked", "PUBLISHED");
        jdbc.update("update media_items set vip_only = true where id = ?", id);
        mockMvc.perform(post("/api/story-ai/chat").contentType(MediaType.APPLICATION_JSON).content(chatBody(id)))
            .andExpect(status().isForbidden());
        verify(agent, never()).storyChat(any());
    }

    @Test
    void vipBindingsFollowTheCurrentReaderEvenWithAWarmIndex() throws Exception {
        String admin = loginAdmin();
        String id = createMedia(admin, "vip-fixture", "PUBLISHED");
        index(id, TARGET_EVIDENCE, "[1.0,0.0]");
        when(agent.vectorize(anyList())).thenReturn(
            new AiAgentClient.AgentVectorizeResponse(List.of(List.of(1.0, 0.0)), VECTOR_MODEL, 2));
        assertEquals(id, ragKnowledge.retrieve(QUERY, 1).get(0).mediaId());
        jdbc.update("update media_items set vip_only = true where id = ?", id);
        assertTrue(ragKnowledge.retrieve(QUERY, 1).isEmpty());
        assertEquals(id, ragKnowledge.retrieve(QUERY, 1, true).get(0).mediaId());
        mockMvc.perform(get("/api/media/{id}/outline", id)).andExpect(status().isForbidden());
        mockMvc.perform(get("/api/media/{id}/outline", id).header(HttpHeaders.AUTHORIZATION, admin))
            .andExpect(status().isOk());
        mockMvc.perform(post("/api/assistant/chat").contentType(MediaType.APPLICATION_JSON).content(chatBody(id)))
            .andExpect(status().isForbidden());
        mockMvc.perform(get("/api/search/semantic").queryParam("q", QUERY))
            .andExpect(jsonPath("$.items").isEmpty());
    }

    @Test
    void unindexedFilmLeavesEvidencePreparationToTheAdminUploadWorkflow() throws Exception {
        String id = createMedia(loginAdmin(), "new-film", "PUBLISHED");
        verify(agent, org.mockito.Mockito.timeout(4000)).submitStoryIndexJob(any());
        mockMvc.perform(post("/api/story-ai/chat").contentType(MediaType.APPLICATION_JSON).content(chatBody(id)))
            .andExpect(status().isConflict())
            .andExpect(jsonPath("$.message").value("剧情证据尚未就绪，请在上传中心查看建库进度"));
        verify(agent, never()).storyChat(any());
        verify(agent, org.mockito.Mockito.times(1)).submitStoryIndexJob(any());
    }

    @Test
    void chatPreservesUpstream429WhileVectorizationKeepsItsFallbackException() throws Exception {
        var upstream = HttpServer.create(new InetSocketAddress("127.0.0.1", 0), 0);
        upstream.createContext("/v1/", exchange -> {
            try (exchange) {
                exchange.getRequestBody().readAllBytes();
                var body = "{\"detail\":\"Agent is busy\"}".getBytes(StandardCharsets.UTF_8);
                exchange.getResponseHeaders().set("Content-Type", "application/json");
                exchange.getResponseHeaders().set("Retry-After", "3");
                exchange.sendResponseHeaders(429, body.length);
                exchange.getResponseBody().write(body);
            }
        });
        upstream.start();
        try {
            var config = new AiProperties();
            config.setAgentUrl("http://127.0.0.1:" + upstream.getAddress().getPort());
            var actualClient = new AiAgentClient(config, objectMapper);
            when(agent.chat(anyString(), anyList()))
                .thenAnswer(call -> actualClient.chat(call.getArgument(0), call.getArgument(1)));
            when(agent.storyChat(any()))
                .thenAnswer(call -> actualClient.storyChat(call.getArgument(0)));

            String mediaId = createMedia(loginAdmin(), "chat-fixture", "PUBLISHED");
            index(mediaId, TARGET_EVIDENCE, "[1.0,0.0]");
            for (String path : List.of("/api/assistant/chat", "/api/story-ai/chat")) {
                mockMvc.perform(post(path).contentType(MediaType.APPLICATION_JSON).content(chatBody(mediaId)))
                    .andExpect(status().isTooManyRequests())
                    .andExpect(header().string(HttpHeaders.RETRY_AFTER, "3"))
                    .andExpect(jsonPath("$.message").value("Agent is busy"));
            }
            assertThrows(AiAgentClient.AgentUnavailableException.class,
                () -> actualClient.vectorize(List.of("fixture")));
        } finally {
            upstream.stop(0);
        }
    }

    private void assertOnlyPublic(String token, String alwaysPublic) throws Exception {
        mockMvc.perform(post("/api/assistant/chat").contentType(MediaType.APPLICATION_JSON).content(chatBody(null)))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.reply", containsString(PUBLIC_EVIDENCE)))
            .andExpect(jsonPath("$.reply", not(containsString(TARGET_EVIDENCE))))
            .andExpect(jsonPath("$.recommendations[*].id", containsInAnyOrder(alwaysPublic)));
        mockMvc.perform(get("/api/search/semantic").queryParam("q", QUERY))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.items[*].media.id", containsInAnyOrder(alwaysPublic)));
        mockMvc.perform(recommend(token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.items[*].id", containsInAnyOrder(alwaysPublic)))
            .andExpect(jsonPath("$.reason", containsString(PUBLIC_EVIDENCE)))
            .andExpect(jsonPath("$.reason", not(containsString(TARGET_EVIDENCE))));
    }

    private void assertBothPublic(String token, String alwaysPublic, String target) throws Exception {
        mockMvc.perform(post("/api/assistant/chat").contentType(MediaType.APPLICATION_JSON).content(chatBody(null)))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.reply", containsString(TARGET_EVIDENCE)))
            .andExpect(jsonPath("$.recommendations[*].id", containsInAnyOrder(alwaysPublic, target)));
        mockMvc.perform(get("/api/search/semantic").queryParam("q", QUERY))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.items[*].media.id", containsInAnyOrder(alwaysPublic, target)));
        mockMvc.perform(recommend(token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.items[*].id", containsInAnyOrder(alwaysPublic, target)));
    }

    private void assertTargetUnavailable(String target) throws Exception {
        mockMvc.perform(post("/api/story-ai/chat").contentType(MediaType.APPLICATION_JSON).content(chatBody(target)))
            .andExpect(status().isNotFound());
        mockMvc.perform(post("/api/assistant/chat").contentType(MediaType.APPLICATION_JSON).content(chatBody(target)))
            .andExpect(status().isNotFound());
        mockMvc.perform(get("/api/media/{id}/outline", target)).andExpect(status().isNotFound());
    }

    private MockHttpServletRequestBuilder recommend(String token) {
        return post("/api/recommendations").header(HttpHeaders.AUTHORIZATION, token)
            .contentType(MediaType.APPLICATION_JSON)
            .content("{\"query\":\"" + QUERY + "\",\"limit\":5}");
    }

    @Test
    void bindingAnUploadToAnotherFilmPreservesOriginalDocumentAndChunks() {
        String owner = "owner-fixture";
        index(owner, PUBLIC_EVIDENCE, "[1.0,0.0]");
        var document = documents.findByMediaId(owner).orElseThrow();
        var rejected = assertThrows(org.springframework.web.server.ResponseStatusException.class,
            () -> ragKnowledge.bindToMedia(document.getUploadUrl(), "other-fixture", "Other film"));
        assertEquals(409, rejected.getStatusCode().value());
        assertEquals(document.getId(), documents.findByMediaId(owner).orElseThrow().getId());
        assertTrue(documents.findByMediaId("other-fixture").isEmpty());
        assertEquals(owner, chunks.findByKnowledgeIdOrderBySequenceNumber(document.getId()).get(0).getMediaId());
    }

    @Test
    void completedVideoAnalysisCanBeQueuedAgainWithDetachedJpaEntities(
        @Autowired com.streamflex.backend.repository.MediaAnalysisRepository analyses,
        @Autowired com.streamflex.backend.service.ContentService content,
        @Autowired com.streamflex.backend.service.MediaSourceResolver sources,
        @Autowired AiProperties properties
    ) {
        var executor = org.mockito.Mockito.mock(org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor.class);
        var worker = new java.util.concurrent.atomic.AtomicReference<Runnable>();
        org.mockito.Mockito.doAnswer(call -> {
            worker.set(call.getArgument(0));
            return null;
        }).when(executor).execute(any(Runnable.class));
        var service = new com.streamflex.backend.service.VideoAnalysisService(
            analyses, content, agent, properties, sources, objectMapper, executor);
        when(agent.analyzeVideo(any())).thenReturn(new AiAgentClient.AgentVideoAnalysisResponse(
            "summary", "", List.of(), List.of(), List.of(), List.of(), List.of(), 0, false, "", "model", "local", 1));
        for (int attempt = 0; attempt < 2; attempt++) {
            assertEquals("QUEUED", service.queue("movie-1").status());
            assertEquals("QUEUED", service.queue("movie-1").status());
            worker.get().run();
            assertEquals("COMPLETED", service.get("movie-1").status());
        }
        verify(agent, org.mockito.Mockito.times(2)).analyzeVideo(any());
    }

    private String chatBody(String mediaId) {
        return chatBody(mediaId, QUERY);
    }

    private String chatBody(String mediaId, String query) {
        String messages = "\"messages\":[{\"role\":\"user\",\"content\":\"" + query + "\"}]";
        return mediaId == null ? "{" + messages + "}" : "{\"mediaId\":\"" + mediaId + "\"," + messages + "}";
    }

    private String loginAdmin() throws Exception {
        String response = mockMvc.perform(post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\":\"admin@streamflex.dev\",\"password\":\"StreamFlexAdmin123!\"}"))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString();
        return "Bearer " + objectMapper.readTree(response).get("token").asText();
    }

    private String createMedia(String token, String title, String publication) throws Exception {
        JsonNode media = objectMapper.readTree(mockMvc.perform(post("/api/admin/media")
                .header(HttpHeaders.AUTHORIZATION, token)
                .contentType(MediaType.APPLICATION_JSON)
                .content(mediaPayload(title, publication)))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString());
        return media.get("id").asText();
    }

    private void updateStatus(String token, String mediaId, String publication) throws Exception {
        mockMvc.perform(put("/api/admin/media/{id}", mediaId)
                .header(HttpHeaders.AUTHORIZATION, token)
                .contentType(MediaType.APPLICATION_JSON)
                .content(mediaPayload("target", publication)))
            .andExpect(status().isOk());
    }

    private String mediaPayload(String title, String publication) {
        return """
            {"type":"movie","title":"%s","subtitle":"","genres":["纪录片"],
             "year":2026,"region":"CN","rating":8.0,"duration":"01:00","quality":"1080P","vipOnly":false,
             "posterUrl":"/images/poster-cosmic.svg","videoUrl":"https://example.test/%s.mp4",
             "description":"Synthetic media","tags":["资料"],"status":"%s","rankScore":8,
             "publishedAt":"2026-11-01","releaseDate":"2026-11-01"}
            """.formatted(title, title, publication);
    }

    private void index(String mediaId, String evidence, String vector) {
        index(mediaId, evidence, vector, 60, 12, 24);
    }

    private void index(String mediaId, String evidence, String vector, double duration, double start, double end) {
        String knowledgeId = "test-" + mediaId;
        var document = new KnowledgeDocumentEntity(
            knowledgeId, "media:" + mediaId, mediaId, "test.mp4", "Fixture", evidence, evidence,
            "{}", "fixture", VECTOR_MODEL, 2, duration, RagKnowledgeService.PIPELINE_VERSION
        );
        document.bindToMedia(mediaId, "Fixture");
        documents.saveAndFlush(document);
        var chunk = new KnowledgeChunkEntity(
            "chunk-" + mediaId, knowledgeId, 0, start, end, "Fixture segment", evidence, vector,
            VECTOR_MODEL, 2, RagKnowledgeService.CHUNK_SEGMENT, "[]"
        );
        chunk.bindToMedia(mediaId);
        chunks.saveAndFlush(chunk);
    }
}
