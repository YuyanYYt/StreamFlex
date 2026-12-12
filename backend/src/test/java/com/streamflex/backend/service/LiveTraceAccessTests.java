package com.streamflex.backend.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.model.MediaItem;
import java.nio.file.*;
import java.util.*;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.web.server.ResponseStatusException;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.Mockito.*;

class LiveTraceAccessTests {
    private final ObjectMapper mapper = new ObjectMapper();
    private final StoryAiLiveTraceService service = new StoryAiLiveTraceService(mapper);

    @Test
    void grantBindsOnePrincipalAndMediaToAnIndependentRun() {
        MediaItem media = mock(MediaItem.class);
        when(media.id()).thenReturn("film");
        UUID id = UUID.randomUUID();
        String runId = service.register(id, media, "guest:one", 100);
        assertNotEquals(id.toString(), runId);
        assertEquals(runId, service.resolveGrant(id, "film", "guest:one").runId().toString());
        assertNull(service.resolveGrant(id, "other", "guest:one"));
        assertNull(service.resolveGrant(id, "film", "guest:two"));
        assertThrows(ResponseStatusException.class, () -> service.register(id, media, "guest:two", 100));
    }

    @Test
    void readsOnlyTheRecordedRunAndItsRealReviewWindows(@TempDir Path root) throws Exception {
        String sha = "a".repeat(64);
        UUID runId = UUID.randomUUID();
        Path run = Files.createDirectories(root.resolve("dialogue-answers").resolve(sha).resolve(runId.toString()));
        Path marker = Files.createDirectory(root.resolve("dialogue-live")).resolve(runId.toString());
        assertEquals(false, service.buildSnapshot(root, runId).get("found"));
        Files.writeString(marker, sha);
        Files.writeString(run.resolve("trace.json"), """
            [{"stage":"intent","evidence":"dialogue"},{"stage":"three_valves_final","seconds":25,"review":"none"}]
            """);
        Files.writeString(run.resolve("viewer-result.json"), "{}");
        var direct = service.buildSnapshot(root, runId);
        assertEquals(false, direct.get("hasReview"));
        assertEquals(List.of(), direct.get("reviewWindows"));
        assertFalse(((List<?>) direct.get("steps")).stream().anyMatch(s -> "Q6".equals(((Map<?, ?>) s).get("moduleId"))));
        assertEquals(false, service.buildSnapshot(root, UUID.randomUUID()).get("found"));

        Files.createDirectories(run.resolve("original-media").resolve("E19-446000-458000-video"));
        Map<?, ?> window = window(service.buildSnapshot(root, runId));
        assertEquals("running", window.get("status"));
        assertEquals(446.0, window.get("startSeconds"));
        Files.writeString(run.resolve("trace.json"), """
            [{"stage":"intent","evidence":"visual"},
             {"stage":"source_review","left":446000,"right":458000,"mode":"video","seconds":13.42}]
            """);
        var completed = service.buildSnapshot(root, runId);
        assertEquals("done", window(completed).get("status"));
        assertEquals(13.42, window(completed).get("seconds"));
        assertEquals("Q8", completed.get("activeModuleId"));
    }

    @Test
    void followsRetrievalAndStreamMilestonesUntilPlayerDelivery(@TempDir Path root) throws Exception {
        var run = new TraceRun(root);
        run.record("intent");
        assertEquals("Q2", run.active().get("moduleId"));
        run.record("three_valves_base_retrieved", Map.of("embedding_seconds", 0.37, "seconds", 0.41));
        assertEquals("Q3", run.active().get("moduleId"));
        run.record("three_valves_retrieval", Map.of("base_rows", 1830, "graph_originals", 517));
        assertEquals("Q4", run.active().get("moduleId"));
        Files.writeString(run.dir.resolve("three-valves-delivery.json"), "{}");
        assertEquals("Q5", run.active().get("moduleId"));
        run.record("three_valves_synthesis_started", Map.of("pass_number", 1));
        assertEquals("等待首字", run.active().get("metric"));
        run.record("three_valves_first_content", Map.of("pass_number", 1, "first_content_seconds", 8.356));
        var writing = run.active();
        assertEquals("正在生成 · 首字 8.36s", writing.get("metric"));
        assertEquals("three_valves_first_content", ((Map<?, ?>) writing.get("packet")).get("stage"));
        run.record("three_valves_final", Map.of("review", "none", "seconds", 14.08, "first_content_seconds", 8.356));
        assertEquals("Q8", run.active().get("moduleId"));
        assertEquals(false, run.snapshot().get("finished"));
        Files.writeString(run.dir.resolve("viewer-result.json"), "{}");
        assertEquals(true, run.snapshot().get("finished"));
    }

    @Test
    void keepsUpfrontReviewBeforeFirstSynthesisWithLegacyRetrieval(@TempDir Path root) throws Exception {
        var run = new TraceRun(root);
        run.record("intent", Map.of("evidence", "visual"));
        run.record("three_valves_retrieval");
        assertEquals("Q6", run.active().get("moduleId"));
        run.record("source_review", Map.of("left", 1000, "right", 3000));
        Files.writeString(run.dir.resolve("three-valves-first-delivery.json"), "{}");
        assertEquals("Q5", run.active().get("moduleId"));
        assertEquals("推理中", run.active().get("metric"));
        run.record("three_valves_final", Map.of("review", "none", "seconds", 4.3));
        assertEquals("Q8", run.active().get("moduleId"));
    }

    @Test
    void keepsSecondSynthesisIndependentFromTheFirstStream(@TempDir Path root) throws Exception {
        var run = new TraceRun(root);
        run.record("intent", Map.of("evidence", "dialogue"));
        run.record("three_valves_retrieval");
        run.record("three_valves_first_content", Map.of("pass_number", 1, "first_content_seconds", 6));
        run.record("three_valves_final", Map.of("review", "video", "seconds", 8));
        assertEquals("Q6", run.active().get("moduleId"));
        run.record("source_review", Map.of("left", 4000, "right", 9000));
        run.record("three_valves_synthesis_started", Map.of("pass_number", 2));
        assertEquals(6, run.snapshot().get("activeStepIndex"));
        assertEquals("等待首字", run.active().get("metric"));
        run.record("three_valves_first_content", Map.of("pass_number", 2, "first_content_seconds", 2.4));
        assertEquals("正在生成 · 首字 2.40s", run.active().get("metric"));
        run.record("three_valves_final", Map.of("review", "none", "seconds", 12));
        assertEquals("Q8", run.active().get("moduleId"));
    }

    @Test
    void countsGateDecisionsAndReturnsFromLoopReviewToDelivery(@TempDir Path root) throws Exception {
        var run = new TraceRun(root);
        run.record("intent");
        run.record("evidence_path");
        Path loop = Files.createDirectory(run.dir.resolve("evidence-loop"));
        Files.writeString(loop.resolve("trace.json"), """
            [{"stage":"gate"},{"stage":"search_finished"},{"stage":"gate"}]
            """);
        assertEquals("第 2 轮补证中", run.active().get("metric"));
        Files.createDirectories(loop.resolve("original-media").resolve("E2-1000-5000-video"));
        assertEquals("Q6", run.active().get("moduleId"));
        Files.writeString(loop.resolve("trace.json"), """
            [{"stage":"judge"},{"stage":"judge"},{"stage":"source_review","left":1000,"right":5000}]
            """);
        assertEquals("Q7", run.active().get("moduleId"));
        assertEquals("第 2 轮补证中", run.active().get("metric"));
        Files.writeString(loop.resolve("trace.json"), """
            [{"stage":"gate"},{"stage":"source_review","left":1000,"right":5000},{"stage":"final"}]
            """);
        assertEquals("Q8", run.active().get("moduleId"));
    }

    private class TraceRun {
        private final Path root;
        private final UUID id = UUID.randomUUID();
        private final Path dir;
        private final List<Map<String, Object>> trace = new ArrayList<>();

        TraceRun(Path root) throws Exception {
            this.root = root;
            String sha = "a".repeat(64);
            dir = Files.createDirectories(root.resolve("dialogue-answers").resolve(sha).resolve(id.toString()));
            Files.writeString(Files.createDirectory(root.resolve("dialogue-live")).resolve(id.toString()), sha);
        }

        void record(String stage) throws Exception {
            record(stage, Map.of());
        }

        void record(String stage, Map<String, Object> details) throws Exception {
            Map<String, Object> event = new HashMap<>(details);
            event.put("stage", stage);
            trace.add(event);
            mapper.writeValue(dir.resolve("trace.json").toFile(), trace);
        }

        Map<String, Object> snapshot() {
            return service.buildSnapshot(root, id);
        }

        Map<?, ?> active() {
            var snapshot = snapshot();
            var steps = (List<?>) snapshot.get("steps");
            var step = (Map<?, ?>) steps.get((int) snapshot.get("activeStepIndex"));
            assertEquals(snapshot.get("activeModuleId"), step.get("moduleId"));
            return step;
        }
    }

    private Map<?, ?> window(Map<String, Object> snapshot) {
        List<?> windows = (List<?>) snapshot.get("reviewWindows");
        assertEquals(1, windows.size());
        return (Map<?, ?>) windows.get(0);
    }
}
