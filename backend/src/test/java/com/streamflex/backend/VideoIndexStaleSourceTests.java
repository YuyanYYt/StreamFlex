package com.streamflex.backend;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.VideoIndexJobEntity;
import com.streamflex.backend.model.VideoIndexStatus;
import com.streamflex.backend.repository.MediaRecordRepository;
import com.streamflex.backend.repository.VideoIndexJobRepository;
import com.streamflex.backend.service.AiAgentClient;
import com.streamflex.backend.model.MediaRecordEntity;
import com.streamflex.backend.service.FileStorageService;
import com.streamflex.backend.service.MediaSourceResolver;
import com.streamflex.backend.service.RagKnowledgeService;
import com.streamflex.backend.service.RealtimeEventService;
import com.streamflex.backend.service.VideoIndexService;
import java.util.List;
import java.util.Optional;
import java.util.concurrent.atomic.AtomicReference;
import org.junit.jupiter.api.Test;
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor;
import org.springframework.transaction.support.TransactionOperations;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.Mockito.doAnswer;
import static org.mockito.Mockito.mock;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.mockito.Mockito.when;

class VideoIndexStaleSourceTests {

    @Test
    void lateProgressAndFailureCannotChangeTerminalJobs() {
        var job = new VideoIndexJobEntity("one", "media:one", "one", "film", "film", null, 0, false);
        job.markReady("k", true, "ready");
        job.markProgress("late", 98, "late");
        job.markChecksum("late");
        job.markFailed("lost response");
        job.markReady("other", false, "duplicate");
        assertEquals(VideoIndexStatus.READY, job.getStatus());
        assertEquals("k", job.getKnowledgeId());
        assertEquals("ready", job.getMessage());
        assertEquals(100, job.getProgress());
        assertNull(job.getChecksum());

        var failed = new VideoIndexJobEntity("two", "media:two", "two", "film", "film", null, 0, false);
        failed.markFailed("original");
        failed.markProgress("late", 98, "late");
        failed.markReady("other", false, "late success");
        failed.markFailed("duplicate");
        assertEquals(VideoIndexStatus.FAILED, failed.getStatus());
        assertEquals("original", failed.getErrorMessage());
    }

    @Test
    void changingVideoWhileAgentRunsCannotReplaceNewKnowledge() {
        Fixture fixture = new Fixture();
        when(fixture.agent.submitIndexJob(any())).thenReturn(
            new AiAgentClient.AgentIndexJobResponse("agent-test", "QUEUED", "QUEUED", 0, "", "", null));
        when(fixture.agent.getIndexJob("agent-test")).thenAnswer(invocation -> {
            fixture.current.set(Optional.of(media("https://example.com/new.mp4")));
            return new AiAgentClient.AgentIndexJobResponse("agent-test", "SUCCEEDED", "DONE", 100, "", "",
                mock(AiAgentClient.AgentIndexVideoResponse.class), "a".repeat(64), "b".repeat(64));
        });

        fixture.service.submitReindex("movie-test", true);
        fixture.worker.get().run();

        fixture.assertDiscarded();
    }

    @Test
    void deletingMediaBeforeChecksumReuseCannotRecreateKnowledge() {
        Fixture fixture = new Fixture();
        when(fixture.agent.vectorize(anyList())).thenReturn(
            new AiAgentClient.AgentVectorizeResponse(List.of(List.of(1.0)), "test", 1));
        fixture.service.submitReindex("movie-test", false);
        fixture.current.set(Optional.empty());
        fixture.worker.get().run();

        fixture.assertDiscarded();
    }

    @Test
    void returningToTheSameUrlDoesNotRestoreAnOldJobsAuthority() {
        Fixture f = new Fixture();
        f.service.submitReindex("movie-test", true);
        when(f.row.getSourceGeneration()).thenReturn(2L);
        f.worker.get().run();
        f.assertDiscarded();
        org.mockito.Mockito.verify(f.agent, org.mockito.Mockito.never()).submitStoryIndexJob(any());
    }

    @Test
    void lostPostResponseCancelsByTheDurableBusinessKeyAndDoesNotStartTheCatalog() {
        Fixture f = new Fixture();
        when(f.agent.submitStoryIndexJob(any())).thenThrow(new AiAgentClient.AgentUnavailableException("lost POST"));
        var view = f.service.submitReindex("movie-test", true);
        String key = view.jobId() + "-1-story";
        when(f.agent.cancelStoryIndexJob(key)).thenAnswer(invocation -> {
            assertEquals("RECONCILING", f.job.get().getStage());
            return new AiAgentClient.AgentIndexJobResponse(key, "FAILED", "CANCELLED", 10, "", "", null);
        });
        f.worker.get().run();
        assertEquals(VideoIndexStatus.FAILED, f.job.get().getStatus());
        org.mockito.Mockito.verify(f.agent).cancelStoryIndexJob(key);
        org.mockito.Mockito.verify(f.agent, org.mockito.Mockito.never()).submitIndexJob(any());
    }

    @Test
    void eightFailedPollsRevokePublicationAndKeepReconciling() {
        Fixture f = new Fixture();
        when(f.agent.getStoryIndexJob("story-test")).thenThrow(new AiAgentClient.AgentUnavailableException("offline"));
        f.service.submitReindex("movie-test", true);
        f.worker.get().run();
        org.mockito.Mockito.verify(f.agent, org.mockito.Mockito.times(8)).getStoryIndexJob("story-test");
        org.mockito.Mockito.verify(f.agent).cancelStoryIndexJob("story-test");
        assertEquals("RECONCILING", f.job.get().getStage());
        verifyNoInteractions(f.knowledge, f.files);
    }

    private static MediaItem media(String url) {
        MediaItem media = mock(MediaItem.class);
        when(media.id()).thenReturn("movie-test");
        when(media.title()).thenReturn("Video");
        when(media.description()).thenReturn("");
        when(media.videoUrl()).thenReturn(url);
        return media;
    }

    private static class Fixture {
        final AiAgentClient agent = mock(AiAgentClient.class);
        final RagKnowledgeService knowledge = mock(RagKnowledgeService.class);
        final FileStorageService files = mock(FileStorageService.class);
        final AtomicReference<VideoIndexJobEntity> job = new AtomicReference<>();
        final AtomicReference<Runnable> worker = new AtomicReference<>();
        final AtomicReference<Optional<MediaItem>> current = new AtomicReference<>(Optional.of(media("https://example.com/old.mp4")));
        final VideoIndexService service;
        final MediaRecordEntity row = mock(MediaRecordEntity.class);

        Fixture() {
            VideoIndexJobRepository jobs = mock(VideoIndexJobRepository.class);
            MediaRecordRepository rows = mock(MediaRecordRepository.class);
            when(row.toModel()).thenAnswer(invocation -> current.get().orElseThrow());
            when(row.getActiveIndexJobId()).thenAnswer(invocation -> job.get() == null ? null : job.get().getId());
            when(rows.findById(anyString())).thenReturn(Optional.of(row));
            when(rows.findLockedById(anyString())).thenAnswer(invocation -> current.get().map(item -> row));
            MediaSourceResolver resolver = mock(MediaSourceResolver.class);
            AiProperties properties = mock(AiProperties.class);
            ThreadPoolTaskExecutor executor = mock(ThreadPoolTaskExecutor.class);
            when(properties.isConfigured()).thenReturn(true);
            when(properties.getIndexTimeoutMinutes()).thenReturn(1);
            when(properties.getIndexPollIntervalMillis()).thenReturn(200L);
            when(agent.submitStoryIndexJob(any())).thenReturn(
                new AiAgentClient.AgentIndexJobResponse("story-test", "QUEUED", "QUEUED", 0, "", "", null));
            when(agent.getStoryIndexJob("story-test")).thenReturn(
                new AiAgentClient.AgentIndexJobResponse("story-test", "SUCCEEDED", "DONE", 100, "", "", null, "a".repeat(64), "b".repeat(64)));
            when(resolver.remoteSnapshot(anyString(), anyString())).thenReturn(java.nio.file.Path.of("snapshot.mp4"));
            when(resolver.resolve(anyString())).thenAnswer(invocation -> new MediaSourceResolver.Source(invocation.getArgument(0), ""));
            when(jobs.findFirstByMediaIdOrderByCreatedAtDesc(anyString())).thenReturn(Optional.empty());
            when(jobs.save(any())).thenAnswer(invocation -> {
                VideoIndexJobEntity saved = invocation.getArgument(0);
                job.set(saved);
                return saved;
            });
            when(jobs.findById(anyString())).thenAnswer(invocation -> Optional.ofNullable(job.get()));
            when(jobs.findLockedById(anyString())).thenAnswer(invocation -> Optional.ofNullable(job.get()));
            doAnswer(invocation -> { worker.set(invocation.getArgument(0)); return null; }).when(executor).execute(any(Runnable.class));
            service = new VideoIndexService(jobs, rows, TransactionOperations.withoutTransaction(),
                files, knowledge, agent, properties, resolver,
                mock(RealtimeEventService.class), mock(com.streamflex.backend.service.VideoPosterService.class), executor);
        }

        void assertDiscarded() {
            assertEquals(VideoIndexStatus.FAILED, job.get().getStatus());
            assertTrue(job.get().getErrorMessage().contains("视频已被替换或删除"));
            verifyNoInteractions(files);
            org.mockito.Mockito.verify(knowledge, org.mockito.Mockito.never()).bindToMedia(any(), any(), any(), org.mockito.ArgumentMatchers.anyLong());
            org.mockito.Mockito.verify(knowledge, org.mockito.Mockito.never()).persistIndexResult(any(), any(), any(), any(), any(), any(), org.mockito.ArgumentMatchers.anyLong());
        }
    }
}
