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
    private final StoryAiLiveTraceService service = new StoryAiLiveTraceService(new ObjectMapper());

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

    private Map<?, ?> window(Map<String, Object> snapshot) {
        List<?> windows = (List<?>) snapshot.get("reviewWindows");
        assertEquals(1, windows.size());
        return (Map<?, ?>) windows.get(0);
    }
}
