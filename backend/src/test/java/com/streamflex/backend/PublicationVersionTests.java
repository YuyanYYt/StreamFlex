package com.streamflex.backend;

import com.streamflex.backend.dto.AdminMediaUpsertRequest;
import com.streamflex.backend.dto.AiChatMessageRequest;
import com.streamflex.backend.dto.AiChatRequest;
import com.streamflex.backend.service.AiAgentClient;
import com.streamflex.backend.service.ContentService;
import com.streamflex.backend.service.PlaybackService;
import com.streamflex.backend.service.RagKnowledgeService;
import com.streamflex.backend.service.StoryAiService;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.Executors;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.function.Executable;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.HttpStatus;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.transaction.support.TransactionSynchronizationManager;
import org.springframework.transaction.support.TransactionTemplate;
import org.springframework.web.server.ResponseStatusException;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@SpringBootTest(properties = {
    "spring.datasource.url=jdbc:h2:mem:streamflex-publication-versions;MODE=PostgreSQL;DB_CLOSE_DELAY=-1;DATABASE_TO_LOWER=TRUE",
    "streamflex.storage.root-path=target/publication-version-storage",
    "streamflex.ai.enabled=true"
})
@ActiveProfiles("test")
class PublicationVersionTests {

    private static final String OLD = "a".repeat(64);
    private static final String NEW = "b".repeat(64);
    private static final String MODEL = "version-test-model";

    @Autowired private RagKnowledgeService knowledge;
    @Autowired private PlaybackService playback;
    @Autowired private ContentService content;
    @Autowired private StoryAiService story;
    @Autowired private JdbcTemplate jdbc;
    @Autowired private TransactionTemplate transactions;
    @MockitoBean private AiAgentClient agent;

    @Test
    void eachFilmUsesItsOwnSnapshotAndNeverFallsBackToAnotherVersion() throws Exception {
        String url = remoteUrl();
        String first = create(url);
        String second = create(url);
        String legacy = create(url);
        byte[] firstBytes = {1, 2, 3};
        byte[] secondBytes = {4, 5, 6};
        String shaA = snapshot(url, firstBytes);
        String shaB = snapshot(url, secondBytes);
        Files.writeString(cache(url).resolve("source.json"), "{\"digest\":\"" + shaB + "\"}");
        publish(first, shaA, OLD, "first");
        publish(second, shaB, NEW, "second");

        var grant = playback.issuePlayback(first, null);
        assertArrayEquals(firstBytes, read(first, grant));
        assertArrayEquals(secondBytes, read(second, playback.issuePlayback(second, null)));
        assertArrayEquals(secondBytes, read(legacy, playback.issuePlayback(legacy, null)));

        publish(first, shaB, NEW, "switched");
        assertStatus(HttpStatus.NOT_FOUND, () -> read(first, grant));
        assertArrayEquals(secondBytes, read(first, playback.issuePlayback(first, null)));
        publish(first, "f".repeat(64), NEW, "missing");
        assertStatus(HttpStatus.NOT_FOUND, () -> playback.issuePlayback(first, null));
    }

    @Test
    void newSourceCannotBorrowALegacyManifestButAnExistingLegacyDocumentSurvivesReindex() throws Exception {
        String url = remoteUrl();
        String id = create(url);
        byte[] bytes = {1, 3, 5};
        String sha = snapshot(url, bytes);
        Files.writeString(cache(url).resolve("source.json"), "{\"digest\":\"" + sha + "\"}");
        var oldGrant = playback.issuePlayback(id, null);
        assertArrayEquals(bytes, read(id, oldGrant));
        jdbc.update("update media_items set active_index_job_id=?, source_generation=1 where id=?", "new-job", id);

        var access = playback.issuePlayback(id, null);
        assertEquals(url, access.url());
        assertNull(access.token());
        assertStatus(HttpStatus.NOT_FOUND, () -> read(id, oldGrant));
        var question = new AiChatRequest(List.of(new AiChatMessageRequest("user", "剧情是什么？")),
            id, sha, null, null);
        assertStatus(HttpStatus.CONFLICT, () -> story.chat(question, null, "viewer"));
        verify(agent, never()).storyChat(any());

        knowledge.persistIndexResult(key(id), "source", sha, index("legacy"), null);
        knowledge.bindToMedia(key(id), id, "legacy", 1);
        assertTrue(knowledge.publicationForMedia(id).isEmpty());
        assertArrayEquals(bytes, read(id, playback.issuePlayback(id, null)));
        when(agent.storyChat(any())).thenAnswer(call -> {
            AiAgentClient.AgentStoryRequest request = call.getArgument(0);
            assertNull(request.sourceSha256());
            assertNull(request.evidenceVersion());
            return new AiAgentClient.AgentStoryResponse("legacy", "fixture", List.of());
        });
        assertEquals("legacy", story.chat(question, null, "viewer").reply());
    }

    @Test
    void replacementAndBindingAreInvisibleUntilCommitAndRollbackRestoresAllChunks() throws Exception {
        String id = create(remoteUrl());
        publish(id, OLD, OLD, "old");
        when(agent.vectorize(any())).thenReturn(vectors());
        assertEquals("old", knowledge.retrieveForMedia(id, "scene", 1).get(0).content());
        var original = knowledge.publicationForMedia(id).orElseThrow();
        var reader = Executors.newSingleThreadExecutor();
        try {
            transactions.executeWithoutResult(status -> {
                knowledge.persistIndexResult(key(id), "source", NEW, index("new"), id, NEW, 0);
                try {
                    var beforeBinding = reader.submit(() -> knowledge.outline(id)).get(5, TimeUnit.SECONDS);
                    assertEquals("old", beforeBinding.summary());
                    assertEquals("old", beforeBinding.chapters().get(0).summary());
                } catch (Exception exception) {
                    throw new AssertionError("读取已提交的旧版目录失败", exception);
                }
                knowledge.bindToMedia(key(id), id, "title", 0);
                assertEquals(NEW, knowledge.publicationForMedia(id).orElseThrow().evidenceVersion());
                status.setRollbackOnly();
            });
        } finally {
            reader.shutdownNow();
        }
        assertEquals(original, knowledge.publicationForMedia(id).orElseThrow());
        assertEquals("old", knowledge.outline(id).chapters().get(0).summary());
        assertEquals(1, knowledge.knowledgeStatus(id).chunkCount());
        assertEquals("old", knowledge.retrieveForMedia(id, "scene", 1).get(0).content());
        publish(id, NEW, NEW, "new");
        assertNotEquals(original.knowledgeId(), knowledge.publicationForMedia(id).orElseThrow().knowledgeId());
        assertEquals("new", knowledge.outline(id).chapters().get(0).summary());
        assertEquals("new", knowledge.retrieveForMedia(id, "scene", 1).get(0).content());
    }

    @Test
    void rechecksTheSelectedKnowledgeAndVisibilityAfterEmbedding() {
        String id = create(remoteUrl());
        publish(id, OLD, OLD, "before");
        when(agent.vectorize(any()))
            .thenAnswer(call -> {
                assertFalse(TransactionSynchronizationManager.isActualTransactionActive());
                publish(id, NEW, NEW, "after");
                return vectors();
            })
            .thenAnswer(call -> {
                assertEquals(1, jdbc.update("update media_items set vip_only=true where id=?", id));
                return vectors();
            })
            .thenReturn(vectors());
        assertStatus(HttpStatus.CONFLICT, () -> knowledge.buildStoryEvidence(id, "scene", 2));
        assertTrue(knowledge.retrieve("after", 30, false).stream().noneMatch(hit -> id.equals(hit.mediaId())));
        assertTrue(knowledge.retrieve("after", 30, true).stream()
            .anyMatch(hit -> id.equals(hit.mediaId()) && "after".equals(hit.content())));
    }

    @Test
    void storyAndLiveTraceRejectAReplacementEvenWhenTheVideoBytesAreUnchanged() throws Exception {
        String url = remoteUrl();
        String id = create(url);
        String sha = snapshot(url, new byte[]{7, 8, 9});
        publish(id, sha, OLD, "before");
        var grant = playback.issuePlayback(id, null);
        assertTrue(grant.url().endsWith("-" + sha));
        UUID trace = UUID.randomUUID();
        var messages = List.of(new AiChatMessageRequest("user", "这一幕发生了什么？"));
        assertStatus(HttpStatus.CONFLICT, () -> story.chat(
            new AiChatRequest(messages, id, NEW, null, null), null, "viewer"));
        verify(agent, never()).storyChat(any());

        when(agent.storyChat(any())).thenAnswer(call -> {
            AiAgentClient.AgentStoryRequest request = call.getArgument(0);
            assertFalse(TransactionSynchronizationManager.isActualTransactionActive());
            assertEquals(sha, request.sourceSha256());
            assertEquals(OLD, request.evidenceVersion());
            publish(id, sha, NEW, "after");
            return new AiAgentClient.AgentStoryResponse("obsolete", "test", List.of());
        });
        assertStatus(HttpStatus.CONFLICT, () -> story.chat(
            new AiChatRequest(messages, id, null, null, trace.toString()), null, "viewer"));
        assertEquals(false, story.liveSnapshot(trace, id, null, "other").get("found"));
        assertStatus(HttpStatus.CONFLICT, () -> story.liveSnapshot(trace, id, null, "viewer"));
        assertStatus(HttpStatus.NOT_FOUND, () -> read(id, grant));
        var refreshed = playback.issuePlayback(id, null);
        assertTrue(refreshed.url().endsWith("-" + sha));
        assertNotEquals(grant.url(), refreshed.url());
        assertArrayEquals(new byte[]{7, 8, 9}, read(id, refreshed));
    }

    @Test
    void reuseRequiresIdenticalEvidenceAndVectorSpaceAndBindingUsesTheTargetGeneration() throws Exception {
        String id = create(remoteUrl());
        String sha = digest(id.getBytes(StandardCharsets.UTF_8));
        String legacy = "legacy-" + id;
        String target = "target-" + id;
        knowledge.persistIndexResult(legacy, "legacy", sha, index("legacy"), null);
        knowledge.bindToMedia(legacy, id, "legacy", 0);
        assertTrue(knowledge.publicationForMedia(id).isEmpty());
        assertTrue(knowledge.reuseByChecksum(target, "target", sha, MODEL, 2, null, OLD, 0).isEmpty());
        publish(id, sha, OLD, "source");
        assertTrue(knowledge.reuseByChecksum(target, "target", sha, MODEL, 2, null, NEW, 0).isEmpty());
        assertTrue(knowledge.reuseByChecksum(target, "target", sha, "other", 2, null, OLD, 0).isEmpty());
        assertTrue(knowledge.reuseByChecksum(target, "target", sha, MODEL, 3, null, OLD, 0).isEmpty());
        assertTrue(knowledge.reuseByChecksum(target, "target", sha, MODEL, 2, null).isEmpty());
        var copy = knowledge.reuseByChecksum(target, "target", sha, MODEL, 2, null, OLD, 0).orElseThrow();
        String destination = create(remoteUrl());
        jdbc.update("update media_items set source_generation=4 where id=?", destination);
        knowledge.bindToMedia(target, destination, "destination", 4);
        assertEquals(new RagKnowledgeService.Publication(copy.knowledgeId(), sha, OLD, 4L),
            knowledge.publicationForMedia(destination).orElseThrow());
        assertEquals(0L, knowledge.publicationForMedia(id).orElseThrow().sourceGeneration());
        assertStatus(HttpStatus.CONFLICT, () -> knowledge.reuseByChecksum(target, "wrong", sha, MODEL, 2, id, OLD, 0));
        jdbc.update("update media_items set source_generation=5 where id=?", destination);
        assertStatus(HttpStatus.CONFLICT, () -> playback.issuePlayback(destination, null));
        assertFalse(knowledge.outline(destination).ready());
        assertTrue(knowledge.retrieveForMedia(destination, "source", 1).isEmpty());
    }

    private String create(String url) {
        return content.createMedia(new AdminMediaUpsertRequest(
            "movie", "Version test", "", List.of("纪录片"), 2026, "CN", 8, "00:12", "1080P",
            false, "/images/poster-cosmic.svg", url, "Test fixture", List.of(), "PUBLISHED",
            50, "2026-11-01", "2026-11-01", "", "", ""
        )).id();
    }

    private void publish(String id, String sha, String version, String summary) {
        transactions.executeWithoutResult(status -> {
            knowledge.persistIndexResult(key(id), "source", sha, index(summary), id, version, 0);
            knowledge.bindToMedia(key(id), id, "title", 0);
        });
    }

    private static AiAgentClient.AgentIndexVideoResponse index(String summary) {
        var chapter = new AiAgentClient.AgentIndexedChunk(
            "chapter", "Chapter", 0, 12, summary, List.of(), List.of(1.0, 0.0));
        return new AiAgentClient.AgentIndexVideoResponse(
            "Title", summary, "Plot", List.of(), List.of(), List.of(), List.of(), List.of(), List.of(),
            List.of("Question"), List.of(chapter), 12, 1, 0, false, "", "fixture", "sample", 1,
            MODEL, 2, false, RagKnowledgeService.PIPELINE_VERSION);
    }

    private static AiAgentClient.AgentVectorizeResponse vectors() {
        return new AiAgentClient.AgentVectorizeResponse(List.of(List.of(1.0, 0.0)), MODEL, 2);
    }

    private byte[] read(String id, PlaybackService.Access grant) throws Exception {
        String version = grant.url().substring(grant.url().lastIndexOf('/') + 1);
        return playback.openPlayback(id, version, grant.token()).getContentAsByteArray();
    }

    private static String remoteUrl() {
        return "https://example.test/" + UUID.randomUUID() + ".mp4";
    }

    private static String key(String id) {
        return "media:" + id;
    }

    private static Path cache(String url) throws Exception {
        return Files.createDirectories(Path.of("target/publication-version-storage/story-sources",
            digest(url.getBytes(StandardCharsets.UTF_8))));
    }

    private static String snapshot(String url, byte[] bytes) throws Exception {
        String sha = digest(bytes);
        Files.write(cache(url).resolve(sha + ".mp4"), bytes);
        return sha;
    }

    private static String digest(byte[] bytes) throws Exception {
        return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(bytes));
    }

    private static void assertStatus(HttpStatus status, Executable operation) {
        assertEquals(status, assertThrows(ResponseStatusException.class, operation).getStatusCode());
    }
}
