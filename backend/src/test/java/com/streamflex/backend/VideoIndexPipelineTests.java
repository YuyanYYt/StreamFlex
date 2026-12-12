package com.streamflex.backend;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.dto.AiCitation;
import com.streamflex.backend.service.AiAgentClient;
import com.streamflex.backend.service.RealtimeEventService;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.atomic.AtomicInteger;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.annotation.DirtiesContext;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.greaterThan;
import static org.hamcrest.Matchers.hasSize;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.timeout;
import static org.mockito.Mockito.times;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * Upload -> automatic chunking and vectorisation -> publish -> retrieval, with the
 * Python agent replaced by a mock that returns a fixed understanding result.
 */
@SpringBootTest(properties = {
    "spring.datasource.url=jdbc:h2:mem:streamflex-index;MODE=PostgreSQL;DB_CLOSE_DELAY=-1;DATABASE_TO_LOWER=TRUE",
    "streamflex.ai.enabled=true",
    "streamflex.ai.index-poll-interval-millis=200",
    "streamflex.storage.root-path=target/test-storage"
})
@AutoConfigureMockMvc
@ActiveProfiles("test")
@DirtiesContext(classMode = DirtiesContext.ClassMode.BEFORE_EACH_TEST_METHOD)
class VideoIndexPipelineTests {

    private static final String EMBEDDING_MODEL = "test-embedding";
    private static final int DIMENSIONS = 64;

    @Autowired
    private org.springframework.jdbc.core.JdbcTemplate jdbc;

    @Autowired
    private com.streamflex.backend.service.VideoIndexService indexService;

    @Autowired
    private com.streamflex.backend.service.RagKnowledgeService rag;

    @Autowired
    private MockMvc mockMvc;

    @Autowired
    private ObjectMapper objectMapper;

    @MockitoBean
    private AiAgentClient aiAgentClient;

    @MockitoBean
    private RealtimeEventService realtime;

    private final java.util.concurrent.atomic.AtomicReference<String> digest = new java.util.concurrent.atomic.AtomicReference<>();

    @BeforeEach
    void stubEmbeddings() {
        when(aiAgentClient.submitStoryIndexJob(any())).thenAnswer(invocation -> {
            AiAgentClient.AgentStoryIndexRequest request = invocation.getArgument(0);
            byte[] bytes = request.localPath().isEmpty() ? new byte[]{1} : Files.readAllBytes(Path.of(request.localPath()));
            digest.set(java.util.HexFormat.of().formatHex(java.security.MessageDigest.getInstance("SHA-256").digest(bytes)));
            return storyJob("QUEUED", "");
        });
        when(aiAgentClient.getStoryIndexJob("story-index-test")).thenAnswer(invocation ->
            new AiAgentClient.AgentIndexJobResponse("story-index-test", "SUCCEEDED", "DONE", 100, "", "",
                null, digest.get(), "c".repeat(64)));

        when(aiAgentClient.vectorize(anyList())).thenAnswer(invocation -> {
            List<String> texts = invocation.getArgument(0);
            return new AiAgentClient.AgentVectorizeResponse(
                texts.stream().map(VideoIndexPipelineTests::embed).toList(),
                EMBEDDING_MODEL,
                DIMENSIONS
            );
        });
    }

    @Test
    void uploadedVideoIsChunkedVectorizedAndServedToEveryAiFeature() throws Exception {
        String adminToken = loginAdmin();
        stubAgentJob("agent-job-1", false);

        JsonNode submitted = upload(adminToken, "polar-station.mp4", "video-bytes-one".getBytes());
        assertEquals("QUEUED", submitted.get("status").asText());
        String uploadUrl = submitted.get("url").asText();

        // Saving is refused while the video is still being indexed.
        mockMvc.perform(post("/api/admin/media")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content(mediaPayload(uploadUrl)))
            .andExpect(status().isConflict());

        JsonNode ready = awaitJob(adminToken, submitted.get("jobId").asText());
        assertEquals("READY", ready.get("status").asText(), ready.toString());
        assertEquals(100, ready.get("progress").asInt());
        assertFalse(ready.get("reused").asBoolean());
        var storyIndex = ArgumentCaptor.forClass(AiAgentClient.AgentStoryIndexRequest.class);
        verify(aiAgentClient).submitStoryIndexJob(storyIndex.capture());
        assertEquals("polar-station.mp4", storyIndex.getValue().title());
        assertTrue(Files.isRegularFile(Path.of(storyIndex.getValue().localPath())));
        JsonNode uploadResult = ready.get("upload");
        assertTrue(uploadResult.get("ready").asBoolean());
        assertEquals(6, uploadResult.get("ragChunkCount").asInt());
        assertEquals(EMBEDDING_MODEL, uploadResult.get("embeddingModel").asText());
        assertEquals(2, uploadResult.get("segmentCount").asInt());
        assertEquals("极地科考站的一天", uploadResult.get("suggestion").get("title").asText());
        assertEquals("纪录片", uploadResult.get("suggestion").get("genres").get(0).asText());

        String created = mockMvc.perform(post("/api/admin/media")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content(mediaPayload(uploadUrl)))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString();
        String mediaId = objectMapper.readTree(created).get("id").asText();

        mockMvc.perform(get("/api/admin/media/{mediaId}/knowledge", mediaId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.pipelineVersion").value("mm-rag-v2"))
            .andExpect(jsonPath("$.chunkCount").value(6))
            .andExpect(jsonPath("$.chunkTypeCounts.segment").value(2))
            .andExpect(jsonPath("$.chunkTypeCounts.chapter").value(2))
            .andExpect(jsonPath("$.durationSeconds").value(120.0));

        mockMvc.perform(get("/api/media/{mediaId}/outline", mediaId))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.ready").value(true))
            .andExpect(jsonPath("$.chapters", hasSize(2)))
            .andExpect(jsonPath("$.chapters[1].title").value("极光观测"))
            .andExpect(jsonPath("$.chapters[1].startSeconds").value(60.0))
            .andExpect(jsonPath("$.chapters[1].summary").value("夜晚队员在站外记录极光。"))
            .andExpect(jsonPath("$.highlights[0].title").value("极光爆发"))
            .andExpect(jsonPath("$.suggestedQuestions", hasSize(3)));

        // Content-level search finds the video by what happens in it and points at the moment.
        mockMvc.perform(get("/api/search/semantic").queryParam("q", "队员在夜晚观测极光"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.available").value(true))
            .andExpect(jsonPath("$.items[0].media.id").value(mediaId))
            .andExpect(jsonPath("$.items[0].startSeconds").value(60.0))
            .andExpect(jsonPath("$.items[0].score", greaterThan(0.2)));

        when(aiAgentClient.storyChat(any()))
            .thenReturn(new AiAgentClient.AgentStoryResponse("[夜晚观测到极光](#clip-C1)。", "story-model",
                List.of(new AiCitation(60, 120, "夜晚观测极光", 0, "C1", null))));
        mockMvc.perform(post("/api/story-ai/chat")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"mediaId\":\"" + mediaId + "\",\"messages\":[{\"role\":\"user\",\"content\":\"极光是什么时候出现的？\"}]}"))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.reply", containsString("[夜晚观测到极光](#clip-C1)")))
            .andExpect(jsonPath("$.citations[0].id").value("C1"))
            .andExpect(jsonPath("$.citations[0].title").value("夜晚观测极光"))
            .andExpect(jsonPath("$.citations[0].startSeconds").value(60.0))
            .andExpect(jsonPath("$.citations[0].endSeconds").value(120.0))
            .andExpect(jsonPath("$.suggestions", hasSize(2)));
        var request = ArgumentCaptor.forClass(AiAgentClient.AgentStoryRequest.class);
        verify(aiAgentClient).storyChat(request.capture());
        assertEquals(mediaId, request.getValue().mediaId());
        assertTrue(Files.isRegularFile(Path.of(request.getValue().localPath())));
        assertEquals("", request.getValue().videoUrl());
        assertEquals("极光是什么时候出现的？", request.getValue().messages().get(0).content());

        // Editing metadata keeps the knowledge; it does not demand a re-index.
        mockMvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders
                .put("/api/admin/media/{mediaId}", mediaId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content(mediaPayload(uploadUrl).replace("RAG pipeline", "Edited subtitle")))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.subtitle").value("Edited subtitle"));
        mockMvc.perform(get("/api/media/{mediaId}/outline", mediaId))
            .andExpect(jsonPath("$.ready").value(true));

        // The identical file is recognised by checksum: no second model run.
        JsonNode second = upload(adminToken, "polar-station-copy.mp4", "video-bytes-one".getBytes());
        JsonNode reused = awaitJob(adminToken, second.get("jobId").asText());
        assertEquals("READY", reused.get("status").asText(), reused.toString());
        assertTrue(reused.get("reused").asBoolean());
        assertEquals(6, reused.get("upload").get("ragChunkCount").asInt());
        verify(aiAgentClient, times(1)).submitIndexJob(any());

        // Pointing the media at another video drops knowledge that described the old one.
        mockMvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders
                .put("/api/admin/media/{mediaId}", mediaId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content(mediaPayload("/media/streamflex-demo.mp4")))
            .andExpect(status().isOk());
        mockMvc.perform(get("/api/media/{mediaId}/outline", mediaId))
            .andExpect(jsonPath("$.ready").value(false));
        mockMvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders
                .put("/api/admin/media/{mediaId}", mediaId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content(mediaPayload(second.get("url").asText())))
            .andExpect(status().isOk());
        mockMvc.perform(get("/api/media/{mediaId}/outline", mediaId))
            .andExpect(jsonPath("$.ready").value(true));

        // Deleting the media removes its knowledge from retrieval.
        mockMvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders
                .delete("/api/admin/media/{mediaId}", mediaId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
            .andExpect(status().isOk());
        mockMvc.perform(get("/api/search/semantic").queryParam("q", "队员在夜晚观测极光"))
            .andExpect(jsonPath("$.items", hasSize(0)));
    }

    @Test
    void notificationFailureCannotDeleteCommittedUploadOrItsReusedCopy() throws Exception {
        String token = loginAdmin();
        stubAgentJob("notify", false);
        doThrow(new IllegalStateException("broadcast unavailable"))
            .when(realtime).publishKnowledgeChanged(eq("READY"), isNull(), any());
        for (boolean reuse : List.of(false, true)) {
            var submitted = upload(token, "notify.mp4", "same-upload".getBytes());
            String id = submitted.get("jobId").asText();
            verify(realtime, timeout(5000).times(2)).publishKnowledgeChanged("READY", null, id);
            var ready = awaitJob(token, id);
            assertEquals("READY", ready.get("status").asText(), ready.toString());
            assertEquals(reuse, ready.get("reused").asBoolean());
            assertEquals(6, ready.at("/upload/ragChunkCount").asInt());
            assertTrue(Files.isRegularFile(Path.of("target/test-storage/videos", ready.get("filename").asText())));
            verify(realtime, times(0)).publishKnowledgeChanged("FAILED", null, id);
        }
        verify(aiAgentClient, times(1)).submitIndexJob(any());
    }

    @Test
    void lostAgentContactDoesNotProveUploadIsSafeToDelete() throws Exception {
        String token = loginAdmin();
        when(aiAgentClient.getStoryIndexJob("story-index-test"))
            .thenThrow(new AiAgentClient.AgentJobLostException("unknown job"));
        var submitted = upload(token, "lost.mp4", "not-confirmed-stopped".getBytes());
        String id = submitted.get("jobId").asText();
        verify(aiAgentClient, timeout(5000)).cancelStoryIndexJob("story-index-test");
        mockMvc.perform(get("/api/admin/uploads/video/jobs/{id}", id)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.status").value("RUNNING"))
            .andExpect(jsonPath("$.stage").value("RECONCILING"));
        assertTrue(Files.isRegularFile(Path.of("target/test-storage/videos", submitted.get("filename").asText())));
    }

    @Test
    void uploadRemainsUnreadyWhenTheStoryEvidenceJobFails() throws Exception {
        String adminToken = loginAdmin();
        when(aiAgentClient.getStoryIndexJob("story-index-test"))
            .thenReturn(storyJob("FAILED", "剧情证据库未完成"));

        JsonNode submitted = upload(adminToken, "uncatalogued.mp4", "unindexed-story".getBytes());
        JsonNode failed = awaitJob(adminToken, submitted.get("jobId").asText());

        assertEquals("FAILED", failed.get("status").asText());
        assertEquals("剧情证据库未完成", failed.get("error").asText());
        assertTrue(failed.get("upload").isNull());
        verify(aiAgentClient, times(0)).submitIndexJob(any());
    }

    @Test
    void failedIndexingRollsBackTheUploadedFile() throws Exception {
        String adminToken = loginAdmin();
        stubAgentJob("agent-job-2", true);

        JsonNode submitted = upload(adminToken, "broken.mp4", "video-bytes-two".getBytes());
        JsonNode failed = awaitJob(adminToken, submitted.get("jobId").asText());

        assertEquals("FAILED", failed.get("status").asText(), failed.toString());
        assertEquals("未能从视频中解码出任何画面", failed.get("error").asText());
        assertTrue(failed.get("upload").isNull());
        verify(realtime, timeout(5000)).publishKnowledgeChanged("FAILED", null, submitted.get("jobId").asText());
        Path stored = Path.of("target/test-storage/videos", submitted.get("filename").asText());
        assertFalse(Files.exists(stored), "failed upload must not leave a file behind");

        mockMvc.perform(post("/api/admin/media")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .contentType(MediaType.APPLICATION_JSON)
                .content(mediaPayload(submitted.get("url").asText())))
            .andExpect(status().isConflict());
    }

    @Test
    void existingMediaCanBeReindexedAndIdenticalVideosShareOneModelRun() throws Exception {
        String adminToken = loginAdmin();
        stubAgentJob("agent-job-3", false);

        JsonNode first = objectMapper.readTree(mockMvc.perform(post("/api/admin/media/movie-1/knowledge/reindex")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString());
        assertEquals("movie-1", first.get("mediaId").asText());
        assertEquals("READY", awaitJob(adminToken, first.get("jobId").asText()).get("status").asText());

        mockMvc.perform(get("/api/media/movie-1/outline"))
            .andExpect(jsonPath("$.ready").value(true))
            .andExpect(jsonPath("$.chapters", hasSize(2)));

        // movie-2 uses the same demo file, so its knowledge is cloned instead of recomputed.
        JsonNode second = objectMapper.readTree(mockMvc.perform(post("/api/admin/media/movie-2/knowledge/reindex")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString());
        JsonNode reused = awaitJob(adminToken, second.get("jobId").asText());
        assertEquals("READY", reused.get("status").asText(), reused.toString());
        assertTrue(reused.get("reused").asBoolean());
        verify(aiAgentClient, times(1)).submitIndexJob(any());

        mockMvc.perform(get("/api/admin/media/movie-2/knowledge")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.chunkCount").value(6));

        // Re-indexing again replaces the document instead of duplicating it.
        JsonNode again = objectMapper.readTree(mockMvc.perform(post("/api/admin/media/movie-1/knowledge/reindex")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken)
                .queryParam("force", "true"))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString());
        assertEquals("READY", awaitJob(adminToken, again.get("jobId").asText()).get("status").asText());
        verify(aiAgentClient, times(2)).submitIndexJob(any());
        mockMvc.perform(get("/api/admin/media/movie-1/knowledge")
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
            .andExpect(status().isOk())
            .andExpect(jsonPath("$.chunkCount").value(6));
    }

    @Test
    void failingTheFinalReadyWriteRollsBackTheReplacementAndAllBindings() throws Exception {
        String token = loginAdmin();
        stubAgentJob("atomic-test", false);
        var first = indexService.submitReindex("movie-3", true);
        assertEquals("READY", awaitJob(token, first.jobId()).get("status").asText());
        var previous = rag.publicationForMedia("movie-3").orElseThrow();
        var oldOutline = rag.outline("movie-3");
        jdbc.execute("ALTER TABLE video_index_jobs ADD CONSTRAINT reject_new_ready CHECK "
            + "(media_id <> 'movie-3' OR status <> 'READY' OR id = '" + first.jobId() + "')");
        try {
            var replacement = indexService.submitReindex("movie-3", true);
            assertEquals("FAILED", awaitJob(token, replacement.jobId()).get("status").asText());
            assertEquals(previous, rag.publicationForMedia("movie-3").orElseThrow());
            assertEquals(oldOutline, rag.outline("movie-3"));
            assertEquals(6, rag.knowledgeStatus("movie-3").chunkCount());
            verify(realtime, times(0)).publishKnowledgeChanged("READY", "movie-3", replacement.jobId());
        } finally {
            jdbc.execute("ALTER TABLE video_index_jobs DROP CONSTRAINT reject_new_ready");
        }
    }

    private byte[] jpeg() throws java.io.IOException {
        var bytes = new java.io.ByteArrayOutputStream();
        var image = new java.awt.image.BufferedImage(64, 32, java.awt.image.BufferedImage.TYPE_INT_RGB);
        javax.imageio.ImageIO.write(image, "jpg", bytes);
        return bytes.toByteArray();
    }

    @Test
    void completedAnalysisSelectsOneCoverAndSavesItUnlessAnEditorChoosesAnother() throws Exception {
        String token = loginAdmin();
        stubAgentJob("poster-test", false);
        when(aiAgentClient.videoPoster(any())).thenReturn(jpeg());
        byte[] content = java.util.UUID.randomUUID().toString().getBytes();
        var upload = upload(token, "cover.mp4", content);
        var ready = awaitJob(token, upload.get("jobId").asText());
        String cover = ready.at("/upload/posterUrl").asText();
        assertEquals("/uploads/posters/auto-" + digest.get() + ".jpg", cover);
        var request = ArgumentCaptor.forClass(AiAgentClient.AgentPosterRequest.class);
        verify(aiAgentClient).videoPoster(request.capture());
        assertTrue(request.getValue().summary().contains("极地科考站的一天"));
        assertEquals(70, request.getValue().highlights().get(0).startSeconds());
        assertEquals("极光观测", request.getValue().chapters().get(1).title());
        mockMvc.perform(get(cover)).andExpect(status().isOk())
            .andExpect(org.springframework.test.web.servlet.result.MockMvcResultMatchers.content().bytes(jpeg()));

        String payload = mediaPayload(upload.get("url").asText());
        String created = mockMvc.perform(post("/api/admin/media").header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON).content(payload.replace("\"posterUrl\": \"/images/poster-cosmic.svg\",", "")))
            .andExpect(status().isOk()).andExpect(jsonPath("$.posterUrl").value(cover))
            .andReturn().getResponse().getContentAsString();
        String mediaId = objectMapper.readTree(created).get("id").asText();
        String custom = "/uploads/posters/editor.jpg";
        mockMvc.perform(org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put("/api/admin/media/" + mediaId)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + token).contentType(MediaType.APPLICATION_JSON)
                .content(payload.replace("/images/poster-cosmic.svg", custom)))
            .andExpect(status().isOk()).andExpect(jsonPath("$.posterUrl").value(custom));
        mockMvc.perform(post("/api/admin/media/" + mediaId + "/poster").header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
            .andExpect(status().isOk()).andExpect(jsonPath("$.posterUrl").value(custom));
        mockMvc.perform(post("/api/admin/media/" + mediaId + "/poster")).andExpect(status().isUnauthorized());
        var copy = upload(token, "copy.mp4", content);
        var duplicate = awaitJob(token, copy.get("jobId").asText());
        assertTrue(duplicate.get("reused").asBoolean());
        assertEquals(cover, duplicate.at("/upload/posterUrl").asText());
        verify(aiAgentClient, times(1)).videoPoster(any());
    }

    @Test
    void badImageDoesNotFailIndexAndRepairUsesStoredOutlineWithoutChangingPublication() throws Exception {
        String token = loginAdmin();
        stubAgentJob("repair-test", false);
        when(aiAgentClient.videoPoster(any())).thenReturn(new byte[]{1, 2, 3});
        var upload = upload(token, "repair.mp4", java.util.UUID.randomUUID().toString().getBytes());
        var ready = awaitJob(token, upload.get("jobId").asText());
        assertEquals("READY", ready.get("status").asText());
        assertTrue(ready.at("/upload/posterUrl").asText("").isBlank());
        String payload = mediaPayload(upload.get("url").asText()).replace("PUBLISHED", "DRAFT");
        String created = mockMvc.perform(post("/api/admin/media").header(HttpHeaders.AUTHORIZATION, "Bearer " + token)
                .contentType(MediaType.APPLICATION_JSON).content(payload))
            .andExpect(status().isOk()).andReturn().getResponse().getContentAsString();
        String id = objectMapper.readTree(created).get("id").asText();
        var previous = rag.publicationForMedia(id);
        when(aiAgentClient.videoPoster(any())).thenReturn(jpeg());
        String expected = "/uploads/posters/auto-" + digest.get() + ".jpg";
        for (int attempt = 0; attempt < 2; attempt++) {
            mockMvc.perform(post("/api/admin/media/" + id + "/poster").header(HttpHeaders.AUTHORIZATION, "Bearer " + token))
                .andExpect(status().isOk()).andExpect(jsonPath("$.posterUrl").value(expected));
        }
        assertEquals(previous, rag.publicationForMedia(id));
        assertEquals("DRAFT", jdbc.queryForObject("select status from media_items where id=?", String.class, id));
        assertEquals(expected, jdbc.queryForObject("select poster_url from media_items where id=?", String.class, id));
        var calls = ArgumentCaptor.forClass(AiAgentClient.AgentPosterRequest.class);
        verify(aiAgentClient, times(3)).videoPoster(calls.capture());
        assertEquals("极光爆发", calls.getValue().highlights().get(0).title());
        assertTrue(calls.getValue().highlights().get(0).posterCandidate());
        assertEquals(2, calls.getValue().chapters().size());
        verify(aiAgentClient, times(1)).submitIndexJob(any());
    }

    private static AiAgentClient.AgentIndexJobResponse storyJob(String status, String error) {
        return new AiAgentClient.AgentIndexJobResponse("story-index-test", status, status, 0, "", error, null);
    }

    private void stubAgentJob(String agentJobId, boolean fail) {
        when(aiAgentClient.submitIndexJob(any())).thenReturn(
            new AiAgentClient.AgentIndexJobResponse(agentJobId, "QUEUED", "QUEUED", 0, "等待解析", "", null)
        );
        AtomicInteger polls = new AtomicInteger();
        when(aiAgentClient.getIndexJob(agentJobId)).thenAnswer(invocation -> {
            if (polls.incrementAndGet() == 1) {
                return new AiAgentClient.AgentIndexJobResponse(
                    agentJobId, "RUNNING", "VISUAL", 50, "多模态片段理解 1/2", "", null
                );
            }
            if (fail) {
                return new AiAgentClient.AgentIndexJobResponse(
                    agentJobId, "FAILED", "FAILED", 50, "视频解析失败", "未能从视频中解码出任何画面", null
                );
            }
            return new AiAgentClient.AgentIndexJobResponse(
                agentJobId, "SUCCEEDED", "DONE", 100, "完成", "", indexResult(), digest.get(), "c".repeat(64)
            );
        });
    }

    private AiAgentClient.AgentIndexVideoResponse indexResult() {
        List<AiAgentClient.AgentIndexedChunk> chunks = new ArrayList<>();
        chunks.add(chunk("summary", "影片摘要", 0, 120, "一段记录极地科考站日常的短片。"));
        chunks.add(chunk("plot", "完整梗概", 0, 120, "影片展示科考站从白天检修设备到夜晚观测极光的一天。"));
        chunks.add(chunk("chapter", "白天检修", 0, 60, "白天检修：工程师在机房检查发电机和通讯设备。"));
        chunks.add(chunk("chapter", "极光观测", 60, 120, "极光观测：夜晚队员在站外记录极光。"));
        chunks.add(chunk("segment", "机房检修", 0, 60, "工程师打开机柜，逐一检查发电机仪表读数。"));
        chunks.add(chunk("segment", "夜空极光", 60, 120, "夜空出现绿色极光，队员架起相机在夜晚观测极光并记录数据。"));
        return new AiAgentClient.AgentIndexVideoResponse(
            "极地科考站的一天",
            "一段记录极地科考站日常的短片。",
            "影片展示科考站从白天检修设备到夜晚观测极光的一天。",
            List.of("纪录片"),
            List.of("极地", "科考"),
            List.of("工程师"),
            List.of(),
            List.of(
                new AiAgentClient.AgentVideoChapter(0, 60, "白天检修", "工程师在机房检查发电机和通讯设备。"),
                new AiAgentClient.AgentVideoChapter(60, 120, "极光观测", "夜晚队员在站外记录极光。")
            ),
            List.of(new AiAgentClient.AgentVideoHighlight(70, 85, "极光爆发", "全片最壮观的画面", true)),
            List.of("科考站白天在做什么？", "极光是什么时候出现的？", "影片的时间线是怎样的？"),
            chunks,
            120,
            2,
            1,
            true,
            "audio-model",
            "video-model",
            "segmented-frames",
            9,
            EMBEDDING_MODEL,
            DIMENSIONS,
            false,
            "mm-rag-v2"
        );
    }

    private AiAgentClient.AgentIndexedChunk chunk(String type, String title, double start, double end, String content) {
        return new AiAgentClient.AgentIndexedChunk(type, title, start, end, content, List.of(), embed(content));
    }

    /** Deterministic bag-of-characters embedding: texts sharing characters are close. */
    private static List<Double> embed(String text) {
        double[] vector = new double[DIMENSIONS];
        text.codePoints().forEach(codePoint -> vector[Math.floorMod(codePoint * 31, DIMENSIONS)] += 1);
        List<Double> values = new ArrayList<>(DIMENSIONS);
        for (double value : vector) {
            values.add(value);
        }
        return values;
    }

    private JsonNode upload(String adminToken, String filename, byte[] content) throws Exception {
        MockMultipartFile file = new MockMultipartFile("file", filename, "video/mp4", content);
        return objectMapper.readTree(mockMvc.perform(multipart("/api/admin/uploads/video/jobs")
                .file(file)
                .content(content)
                .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString());
    }

    private JsonNode awaitJob(String adminToken, String jobId) throws Exception {
        JsonNode job = null;
        for (int attempt = 0; attempt < 100; attempt++) {
            job = objectMapper.readTree(mockMvc.perform(get("/api/admin/uploads/video/jobs/{jobId}", jobId)
                    .header(HttpHeaders.AUTHORIZATION, "Bearer " + adminToken))
                .andExpect(status().isOk())
                .andReturn().getResponse().getContentAsString());
            String jobStatus = job.get("status").asText();
            if ("READY".equals(jobStatus) || "FAILED".equals(jobStatus)) {
                return job;
            }
            Thread.sleep(100);
        }
        return job;
    }

    private String loginAdmin() throws Exception {
        String response = mockMvc.perform(post("/api/auth/login")
                .contentType(MediaType.APPLICATION_JSON)
                .content("{\"email\":\"admin@streamflex.dev\",\"password\":\"StreamFlexAdmin123!\"}"))
            .andExpect(status().isOk())
            .andReturn().getResponse().getContentAsString();
        return objectMapper.readTree(response).get("token").asText();
    }

    private String mediaPayload(String videoUrl) {
        return """
            {
              "type": "movie",
              "title": "极地科考站的一天",
              "subtitle": "RAG pipeline",
              "genres": ["纪录片"],
              "year": 2026,
              "region": "CN",
              "rating": 8.6,
              "duration": "02:00",
              "quality": "1080P",
              "vipOnly": false,
              "posterUrl": "/images/poster-cosmic.svg",
              "videoUrl": "%s",
              "description": "Uploaded through the automatic index pipeline.",
              "tags": ["极地"],
              "status": "PUBLISHED",
              "rankScore": 90,
              "publishedAt": "2026-03-30T12:00:00Z",
              "releaseDate": "2026-03-30",
              "badge": "测试",
              "creatorName": "QA Bot",
              "creatorFollowers": "100"
            }
            """.formatted(videoUrl);
    }
}
