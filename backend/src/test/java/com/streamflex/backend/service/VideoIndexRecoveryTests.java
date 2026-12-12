package com.streamflex.backend.service;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.UploadResponse;
import com.streamflex.backend.model.VideoIndexJobEntity;
import com.streamflex.backend.model.VideoIndexStatus;
import com.streamflex.backend.repository.MediaRecordRepository;
import com.streamflex.backend.repository.VideoIndexJobRepository;
import java.nio.file.Path;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.RejectedExecutionException;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor;
import org.springframework.transaction.support.TransactionOperations;
import org.springframework.web.server.ResponseStatusException;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.mockito.Mockito.*;

class VideoIndexRecoveryTests {
    private static final String NAME = "a".repeat(32) + ".mp4";
    private static final String URL = "/uploads/videos/" + NAME;
    private final VideoIndexJobRepository jobs = mock(VideoIndexJobRepository.class);
    private final MediaRecordRepository media = mock(MediaRecordRepository.class);
    private final FileStorageService files = mock(FileStorageService.class);
    private final RagKnowledgeService knowledge = mock(RagKnowledgeService.class);
    private final AiAgentClient agent = mock(AiAgentClient.class);
    private final AiProperties properties = mock(AiProperties.class);
    private final ThreadPoolTaskExecutor executor = mock(ThreadPoolTaskExecutor.class);
    private final VideoIndexService service = new VideoIndexService(jobs, media, TransactionOperations.withoutTransaction(),
        files, knowledge, agent, properties,
        mock(MediaSourceResolver.class), mock(RealtimeEventService.class), mock(com.streamflex.backend.service.VideoPosterService.class), executor);

    private VideoIndexJobEntity upload(String id) {
        return new VideoIndexJobEntity(id, URL, null, "film.mp4", NAME, "video/mp4", 20, true);
    }

    @Test
    void recoveryRechecksTheLockedStateAndPreservesFilesWhenAgentExitIsUnknown() {
        var stale = upload("committed");
        var committed = upload("committed");
        committed.markReady("kb", false, "done");
        var interrupted = upload("interrupted");
        when(jobs.findByStatusIn(any())).thenReturn(List.of(stale, interrupted));
        when(jobs.findLockedById("committed")).thenReturn(Optional.of(committed));
        when(jobs.findLockedById("interrupted")).thenReturn(Optional.of(interrupted));
        service.failInterruptedJobs();
        assertEquals(VideoIndexStatus.READY, committed.getStatus());
        assertEquals(VideoIndexStatus.FAILED, interrupted.getStatus());
        verifyNoInteractions(knowledge, files);
    }

    @Test
    void restartRevokesBeforeCancelAndRequiresConfirmedExitEvenIfTheAgentFinishesLate() {
        var job = upload("pending");
        job.prepare(0, java.time.Instant.now().plusSeconds(120));
        job.markProgress("CATALOG", 82, "catalog");
        job.recordDispatch("catalog", "remote");
        when(jobs.findByStatusIn(any())).thenReturn(List.of(job));
        when(jobs.findLockedById("pending")).thenReturn(Optional.of(job));
        service.failInterruptedJobs();
        job.markReady("obsolete", false, "late");
        job.markProgress("DONE", 100, "late");
        assertEquals("RECONCILING", job.getStage());
        when(agent.cancelIndexJob("remote"))
            .thenReturn(new AiAgentClient.AgentIndexJobResponse("remote", "RUNNING", "CANCELLING", 82, "", "", null))
            .thenReturn(new AiAgentClient.AgentIndexJobResponse("remote", "SUCCEEDED", "DONE", 100, "", "", null));
        service.recoverPendingJobs();
        assertEquals("CANCELLING", job.getStage());
        verifyNoInteractions(files);
        service.recoverPendingJobs();
        assertEquals(VideoIndexStatus.FAILED, job.getStatus());
        assertEquals("DONE", job.getCleanupState());
        verify(files).deleteStoredVideo(URL);
        verify(agent, never()).submitIndexJob(any());
    }

    @Test
    void unacknowledgedCancellationIsQuarantinedAndBindingCannotRaceCleanup() {
        var job = upload("unknown");
        job.prepare(0, java.time.Instant.now().minusSeconds(1));
        job.markProgress("STORY_SOURCE", 2, "");
        job.recordDispatch("story", job.clientKey("story"));
        when(jobs.findByStatusIn(any())).thenReturn(List.of(job));
        when(jobs.findById(job.getId())).thenReturn(Optional.of(job));
        when(jobs.findLockedById(job.getId())).thenReturn(Optional.of(job));
        when(jobs.findByUploadUrlAndOwnsFileTrue(URL)).thenReturn(List.of(job));
        var timeout = assertThrows(ResponseStatusException.class, () -> service.awaitUpload(job.getId()));
        assertEquals(504, timeout.getStatusCode().value());
        assertEquals(job.getId(), timeout.getHeaders().getFirst("X-Video-Index-Job-Id"));
        assertEquals("STORY_SOURCE", job.getStage());
        verifyNoInteractions(agent);
        for (int i = 0; i < 8; i++) service.recoverPendingJobs();
        verify(agent, times(8)).cancelStoryIndexJob(job.clientKey("story"));
        assertEquals("RETAINED", job.getCleanupState());
        assertEquals(VideoIndexStatus.FAILED, job.getStatus());
        assertThrows(ResponseStatusException.class, () -> service.lockUploadForBinding(URL));
        verifyNoInteractions(files);
    }

    @Test
    void cleanupAfterIoFailureIsIdempotentAndRechecksOwnership() {
        var job = upload("cleanup");
        job.markFailed("worker stopped");
        job.recordCleanup("PENDING");
        when(jobs.findByCleanupState("PENDING")).thenReturn(List.of(job));
        when(jobs.findByUploadUrlAndOwnsFileTrue(URL)).thenReturn(List.of(job));
        when(jobs.findLockedById(job.getId())).thenReturn(Optional.of(job));
        doThrow(new java.io.UncheckedIOException(new java.io.IOException())).doNothing()
            .when(files).deleteStoredVideo(URL);
        service.recoverPendingJobs();
        assertEquals("PENDING", job.getCleanupState());
        assertThrows(ResponseStatusException.class, () -> service.lockUploadForBinding(URL));
        service.recoverPendingJobs();
        service.recoverPendingJobs();
        verify(files, times(2)).deleteStoredVideo(URL);
        assertEquals("DONE", job.getCleanupState());
    }

    @ParameterizedTest
    @ValueSource(strings = {"unreferenced", "job", "media", "knowledge", "lookup-error"})
    void queueRejectionReclaimsOnlyAnExclusiveUpload(String reference) {
        when(properties.isConfigured()).thenReturn(true);
        var file = new MockMultipartFile("file", "film.mp4", "video/mp4", new byte[20]);
        when(files.storeVideoForValidation(file)).thenReturn(new FileStorageService.StoredUpload(
            UploadResponse.storedOnly(URL, NAME, "video/mp4", 20), Path.of(NAME)));
        var stored = new java.util.concurrent.atomic.AtomicReference<VideoIndexJobEntity>();
        when(jobs.save(any())).thenAnswer(call -> { stored.set(call.getArgument(0)); return stored.get(); });
        when(jobs.findLockedById(anyString())).thenAnswer(call -> Optional.of(stored.get()));
        doThrow(new RejectedExecutionException()).when(executor).execute(any(Runnable.class));
        when(jobs.existsByUploadUrlAndIdNot(eq(URL), anyString())).thenReturn(reference.equals("job"));
        when(media.existsByVideoUrl(URL)).thenReturn(reference.equals("media"));
        when(knowledge.hasKnowledge(URL)).thenReturn(reference.equals("knowledge"));
        if (reference.equals("lookup-error")) when(knowledge.hasKnowledge(URL)).thenThrow(new IllegalStateException());

        var error = assertThrows(ResponseStatusException.class, () -> service.submitUpload(file));
        assertEquals(429, error.getStatusCode().value());
        verify(files, times(reference.equals("unreferenced") ? 1 : 0)).deleteStoredVideo(URL);
        verify(files, never()).deleteStoredFile(any());
        verify(knowledge, never()).deleteByUploadUrl(any());
    }
}
