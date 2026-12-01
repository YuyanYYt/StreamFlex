package com.streamflex.backend;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.VideoIndexJobEntity;
import com.streamflex.backend.model.VideoIndexStatus;
import com.streamflex.backend.repository.VideoIndexJobRepository;
import com.streamflex.backend.service.AiAgentClient;
import com.streamflex.backend.service.ContentService;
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

import static org.junit.jupiter.api.Assertions.assertEquals;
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
    void changingVideoWhileAgentRunsCannotReplaceNewKnowledge() {
        Fixture fixture = new Fixture();
        when(fixture.agent.submitIndexJob(any())).thenReturn(
            new AiAgentClient.AgentIndexJobResponse("agent-test", "QUEUED", "QUEUED", 0, "", "", null));
        when(fixture.agent.getIndexJob("agent-test")).thenAnswer(invocation -> {
            fixture.current.set(Optional.of(media("https://example.com/new.mp4")));
            return new AiAgentClient.AgentIndexJobResponse("agent-test", "SUCCEEDED", "DONE", 100, "", "",
                mock(AiAgentClient.AgentIndexVideoResponse.class));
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

        Fixture() {
            VideoIndexJobRepository jobs = mock(VideoIndexJobRepository.class);
            ContentService content = mock(ContentService.class);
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
            when(content.requireMedia("movie-test")).thenAnswer(invocation -> current.get().orElseThrow());
            when(content.findMedia("movie-test")).thenAnswer(invocation -> current.get());
            when(resolver.resolve(anyString())).thenAnswer(invocation -> new MediaSourceResolver.Source(invocation.getArgument(0), ""));
            when(jobs.findFirstByMediaIdOrderByCreatedAtDesc(anyString())).thenReturn(Optional.empty());
            when(jobs.save(any())).thenAnswer(invocation -> {
                VideoIndexJobEntity saved = invocation.getArgument(0);
                job.set(saved);
                return saved;
            });
            when(jobs.findById(anyString())).thenAnswer(invocation -> Optional.ofNullable(job.get()));
            doAnswer(invocation -> { worker.set(invocation.getArgument(0)); return null; }).when(executor).execute(any(Runnable.class));
            service = new VideoIndexService(jobs, files, knowledge, agent, properties, content, resolver,
                mock(RealtimeEventService.class), executor);
        }

        void assertDiscarded() {
            assertEquals(VideoIndexStatus.FAILED, job.get().getStatus());
            assertTrue(job.get().getErrorMessage().contains("视频已被替换或删除"));
            verifyNoInteractions(knowledge, files);
        }
    }
}
