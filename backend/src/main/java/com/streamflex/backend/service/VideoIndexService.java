package com.streamflex.backend.service;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.UploadResponse;
import com.streamflex.backend.dto.VideoIndexJobView;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.VideoIndexJobEntity;
import com.streamflex.backend.model.VideoIndexStatus;
import com.streamflex.backend.repository.VideoIndexJobRepository;
import jakarta.annotation.PostConstruct;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.time.Duration;
import java.time.Instant;
import java.util.HexFormat;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.RejectedExecutionException;
import java.util.function.Consumer;
import java.util.function.Function;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Qualifier;
import org.springframework.http.HttpStatus;
import org.springframework.scheduling.concurrent.ThreadPoolTaskExecutor;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;
import org.springframework.web.server.ResponseStatusException;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.transaction.event.TransactionalEventListener;

/**
 * Orchestrates automatic indexing of a video: checksum, duplicate reuse, the agent's
 * causal evidence indexing, and transactional storage of the platform knowledge
 * used for outlines and search. Each background stage reports progress.
 */
@Service
public class VideoIndexService {

    private static final Logger log = LoggerFactory.getLogger(VideoIndexService.class);
    private static final int MAX_POLL_FAILURES = 8;

    private final VideoIndexJobRepository jobRepository;
    private final FileStorageService fileStorageService;
    private final RagKnowledgeService ragKnowledgeService;
    private final AiAgentClient aiAgentClient;
    private final AiProperties aiProperties;
    private final ContentService contentService;
    private final MediaSourceResolver mediaSourceResolver;
    private final RealtimeEventService realtimeEventService;
    private final ThreadPoolTaskExecutor executor;

    public VideoIndexService(
        VideoIndexJobRepository jobRepository,
        FileStorageService fileStorageService,
        RagKnowledgeService ragKnowledgeService,
        AiAgentClient aiAgentClient,
        AiProperties aiProperties,
        ContentService contentService,
        MediaSourceResolver mediaSourceResolver,
        RealtimeEventService realtimeEventService,
        @Qualifier("videoAnalysisExecutor") ThreadPoolTaskExecutor executor
    ) {
        this.jobRepository = jobRepository;
        this.fileStorageService = fileStorageService;
        this.ragKnowledgeService = ragKnowledgeService;
        this.aiAgentClient = aiAgentClient;
        this.aiProperties = aiProperties;
        this.contentService = contentService;
        this.mediaSourceResolver = mediaSourceResolver;
        this.realtimeEventService = realtimeEventService;
        this.executor = executor;
    }

    /** Jobs cannot survive a restart: their worker thread and the agent job are gone. */
    @PostConstruct
    void failInterruptedJobs() {
        jobRepository.findByStatusIn(List.of(VideoIndexStatus.QUEUED, VideoIndexStatus.RUNNING)).forEach(job -> {
            job.markFailed("服务重启导致解析中断，请重新上传或重建知识库");
            jobRepository.save(job);
            if (job.isOwnsFile()) {
                ragKnowledgeService.deleteByUploadUrl(job.getUploadUrl());
                fileStorageService.deleteStoredVideo(job.getUploadUrl());
            }
        });
    }

    /** Stores an uploaded video and starts indexing it in the background. */
    public VideoIndexJobView submitUpload(MultipartFile file) {
        fileStorageService.validateVideo(file);
        requireAi();
        FileStorageService.StoredUpload stored = fileStorageService.storeVideoForValidation(file);
        UploadResponse upload = stored.response();
        String sourceFilename = file.getOriginalFilename() == null || file.getOriginalFilename().isBlank()
            ? upload.filename()
            : file.getOriginalFilename();
        VideoIndexJobEntity job = new VideoIndexJobEntity(
            newJobId(),
            upload.url(),
            null,
            sourceFilename,
            upload.filename(),
            upload.contentType(),
            upload.size(),
            true
        );
        jobRepository.save(job);
        String localPath = stored.path().toAbsolutePath().normalize().toString();
        try {
            executor.execute(() -> run(job.getId(), sourceFilename, "", "", localPath, false, null));
        } catch (RejectedExecutionException exception) {
            fileStorageService.deleteStoredFile(stored.path());
            update(job.getId(), current -> current.markFailed("视频解析队列已满"));
            throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS, "视频解析队列已满，请稍后重试");
        }
        return toView(job);
    }

    /** Rebuilds the knowledge of an existing media item from its current video. */
    public record SavedSourceJob(String jobId, MediaItem media) {}

    /** Join the film-save transaction so leaving the editor cannot drop the job. */
    public SavedSourceJob registerSavedSource(MediaItem media) {
        String filename = media.videoUrl().substring(media.videoUrl().lastIndexOf('/') + 1);
        var job = new VideoIndexJobEntity(newJobId(), "media:" + media.id(), media.id(), media.title(),
            filename, null, 0, false);
        if (!aiProperties.isConfigured()) job.markFailed("剧情服务未配置，请在配置完成后重建");
        jobRepository.save(job);
        return new SavedSourceJob(job.getId(), media);
    }

    @TransactionalEventListener
    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void dispatchSavedSource(SavedSourceJob event) {
        if (!aiProperties.isConfigured()) return;
        MediaItem media = event.media();
        try {
            var source = mediaSourceResolver.resolve(media.videoUrl());
            executor.execute(() -> run(event.jobId(), media.title(), media.description(), source.remoteUrl(),
                source.localPath(), false, media.videoUrl()));
        } catch (IllegalArgumentException | RejectedExecutionException exception) {
            update(event.jobId(), job -> job.markFailed(describe(exception)));
        }
    }

    public synchronized VideoIndexJobView submitReindex(String mediaId, boolean force) {
        requireAi();
        MediaItem media = contentService.requireMedia(mediaId);
        jobRepository.findFirstByMediaIdOrderByCreatedAtDesc(mediaId)
            .filter(existing -> !existing.getStatus().isFinished())
            .ifPresent(existing -> {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "该影片的知识库正在构建中");
            });
        MediaSourceResolver.Source source;
        try {
            source = mediaSourceResolver.resolve(media.videoUrl());
        } catch (IllegalArgumentException exception) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, exception.getMessage());
        }
        String uploadKey = media.videoUrl().startsWith("/uploads/videos/") ? media.videoUrl() : "media:" + mediaId;
        long size = 0;
        if (source.isLocal()) {
            try {
                size = Files.size(Path.of(source.localPath()));
            } catch (Exception ignored) {
                // Size is informational only.
            }
        }
        VideoIndexJobEntity job = new VideoIndexJobEntity(
            newJobId(),
            uploadKey,
            mediaId,
            media.title(),
            media.videoUrl().substring(media.videoUrl().lastIndexOf('/') + 1),
            null,
            size,
            false
        );
        jobRepository.save(job);
        try {
            executor.execute(() -> run(
                job.getId(), media.title(), media.description(), source.remoteUrl(), source.localPath(), force, media.videoUrl()
            ));
        } catch (RejectedExecutionException exception) {
            update(job.getId(), current -> current.markFailed("视频解析队列已满"));
            throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS, "视频解析队列已满，请稍后重试");
        }
        return toView(job);
    }

    public VideoIndexJobView getJob(String jobId) {
        return toView(requireJob(jobId));
    }

    public VideoIndexJobView latestJobForMedia(String mediaId) {
        return jobRepository.findFirstByMediaIdOrderByCreatedAtDesc(mediaId)
            .map(this::toView)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "该影片没有知识库构建任务"));
    }

    public List<VideoIndexJobView> recentJobs() {
        return jobRepository.findTop20ByOrderByCreatedAtDesc().stream().map(this::toView).toList();
    }

    /** Blocks until the job finishes; keeps the original synchronous upload endpoint working. */
    public UploadResponse awaitUpload(String jobId) {
        Instant deadline = Instant.now().plus(Duration.ofMinutes(Math.max(1, aiProperties.getIndexTimeoutMinutes())));
        while (true) {
            VideoIndexJobEntity job = requireJob(jobId);
            if (job.getStatus() == VideoIndexStatus.READY) {
                return toView(job).upload();
            }
            if (job.getStatus() == VideoIndexStatus.FAILED) {
                throw new ResponseStatusException(
                    HttpStatus.BAD_GATEWAY,
                    "视频解析或 RAG 知识库写入失败：" + job.getErrorMessage()
                );
            }
            if (Instant.now().isAfter(deadline)) {
                throw new ResponseStatusException(HttpStatus.GATEWAY_TIMEOUT, "视频解析超时");
            }
            sleep(500);
        }
    }

    private void run(
        String jobId,
        String title,
        String description,
        String remoteUrl,
        String localPath,
        boolean force,
        String expectedVideoUrl
    ) {
        VideoIndexJobEntity job = requireJob(jobId);
        try {
            Instant deadline = Instant.now().plus(Duration.ofMinutes(Math.max(1, aiProperties.getIndexTimeoutMinutes())));
            requireCurrentSource(job, expectedVideoUrl);
            update(jobId, current -> current.markProgress("STORY_SOURCE", 2, "建立多模态剧情证据库"));
            var storyJob = aiAgentClient.submitStoryIndexJob(
                new AiAgentClient.AgentStoryIndexRequest(title, localPath, remoteUrl, force)
            );
            var publication = awaitAgent(jobId, storyJob.jobId(), aiAgentClient::getStoryIndexJob, deadline, 2, 82);
            String checksum = publication.sourceSha256();
            if (checksum == null || !checksum.matches("[0-9a-f]{64}")
                || publication.evidenceVersion() == null || !publication.evidenceVersion().matches("[0-9a-f]{64}")
                || (!localPath.isEmpty() && !checksum.equals(sha256(Path.of(localPath))))) {
                throw new IllegalStateException("剧情建库回执与当前片源不匹配");
            }
            update(jobId, current -> current.markChecksum(checksum));
            update(jobId, current -> current.markProgress("FUSION", 82, "剧情证据库已就绪，正在准备影片简介与章节"));

            if (!force) {
                // Only vectors from the embedding space used for queries are worth reusing.
                AiAgentClient.AgentVectorizeResponse probe = aiAgentClient.vectorize(List.of("知识库向量空间探测"));
                synchronized (contentService) {
                    requireCurrentSource(job, expectedVideoUrl);
                    var reused = ragKnowledgeService.reuseByChecksum(
                        job.getUploadUrl(),
                        job.getSourceFilename(),
                        checksum,
                        probe.model(),
                        probe.dimensions(),
                        job.getMediaId()
                    );
                    if (reused.isPresent()) {
                        finish(jobId, reused.get().knowledgeId(), true, "剧情证据库已就绪，已复用相同视频的影片资料");
                        return;
                    }
                }
            }

            AiAgentClient.AgentIndexJobResponse agentJob = aiAgentClient.submitIndexJob(
                new AiAgentClient.AgentIndexVideoRequest(
                    jobId,
                    title,
                    description == null ? "" : description,
                    remoteUrl,
                    localPath,
                    aiProperties.getVideoAnalysisFps(),
                    publication.evidenceVersion()
                )
            );
            var result = awaitAgent(jobId, agentJob.jobId(), aiAgentClient::getIndexJob, deadline, 82, 96).result();
            if (result == null) {
                throw new IllegalStateException("AI Agent 未返回影片解析结果");
            }

            update(jobId, current -> current.markProgress("STORING", 97, "写入 RAG 知识库"));
            // Admin source changes use this same monitor. Check and commit together so
            // a slow job can never replace the knowledge of a newer video source.
            synchronized (contentService) {
                requireCurrentSource(job, expectedVideoUrl);
                RagKnowledgeService.IngestedKnowledge knowledge = ragKnowledgeService.persistIndexResult(
                    job.getUploadUrl(),
                    job.getSourceFilename(),
                    checksum,
                    result,
                    job.getMediaId()
                );
                finish(jobId, knowledge.knowledgeId(), false, "剧情证据库和影片资料均已就绪");
            }
        } catch (Exception exception) {
            String message = describe(exception);
            log.warn("Video index job {} failed: {}", jobId, message);
            if (job.isOwnsFile()) {
                ragKnowledgeService.deleteByUploadUrl(job.getUploadUrl());
                fileStorageService.deleteStoredVideo(job.getUploadUrl());
            }
            update(jobId, current -> current.markFailed(message));
            publish(jobId);
        }
    }

    private void requireCurrentSource(VideoIndexJobEntity job, String expectedVideoUrl) {
        if (job.getMediaId() == null) {
            return;
        }
        MediaItem media = contentService.findMedia(job.getMediaId()).orElse(null);
        if (media == null || !media.videoUrl().equals(expectedVideoUrl)) {
            throw new IllegalStateException("视频已被替换或删除，本次知识库结果已作废，请为当前视频重新构建");
        }
    }

    private void finish(String jobId, String knowledgeId, boolean reused, String message) {
        VideoIndexJobEntity job = requireJob(jobId);
        if (job.getMediaId() != null) {
            MediaItem media = contentService.requireMedia(job.getMediaId());
            ragKnowledgeService.bindToMedia(job.getUploadUrl(), media.id(), media.title());
        }
        update(jobId, current -> current.markReady(knowledgeId, reused, message));
        publish(jobId);
    }

    private AiAgentClient.AgentIndexJobResponse awaitAgent(
        String jobId, String agentJobId, Function<String, AiAgentClient.AgentIndexJobResponse> getJob,
        Instant deadline, int startProgress, int endProgress
    ) {
        int failures = 0;
        while (Instant.now().isBefore(deadline)) {
            sleep(Math.max(200, aiProperties.getIndexPollIntervalMillis()));
            AiAgentClient.AgentIndexJobResponse state;
            try {
                state = getJob.apply(agentJobId);
                failures = 0;
            } catch (AiAgentClient.AgentJobLostException exception) {
                throw new IllegalStateException("AI Agent 已重启，请重新上传或在上传中心重建知识库");
            } catch (AiAgentClient.AgentUnavailableException exception) {
                if (++failures >= MAX_POLL_FAILURES) {
                    throw exception;
                }
                continue;
            }
            if (state.succeeded()) {
                return state;
            }
            if (state.failed()) {
                throw new IllegalStateException(
                    state.error() == null || state.error().isBlank() ? "AI Agent 解析失败" : state.error()
                );
            }
            int progress = startProgress + (int) Math.round(
                (endProgress - startProgress) * Math.max(0, Math.min(state.progress(), 100)) / 100.0
            );
            update(jobId, current -> current.markProgress(state.stage(), progress, state.message()));
        }
        throw new IllegalStateException("视频解析超过 " + aiProperties.getIndexTimeoutMinutes() + " 分钟，请重试建库");
    }

    private VideoIndexJobView toView(VideoIndexJobEntity job) {
        UploadResponse upload = null;
        if (job.getStatus() == VideoIndexStatus.READY) {
            upload = ragKnowledgeService.describeUpload(job.getUploadUrl(), job.isReused())
                .map(knowledge -> new UploadResponse(
                    job.getUploadUrl(),
                    job.getStoredFilename(),
                    job.getContentType(),
                    job.getSizeBytes(),
                    true,
                    knowledge.knowledgeId(),
                    knowledge.summary(),
                    knowledge.chunkCount(),
                    knowledge.embeddingModel(),
                    knowledge.embeddingDimensions(),
                    knowledge.sampledFrames(),
                    knowledge.audioTrackPresent(),
                    knowledge.audioSummarySegmentCount(),
                    knowledge.audioSummaryModel(),
                    knowledge.segmentCount(),
                    knowledge.durationSeconds(),
                    job.isReused(),
                    knowledge.suggestion()
                ))
                .orElse(null);
        }
        return new VideoIndexJobView(
            job.getId(),
            job.getStatus().name(),
            job.getStage(),
            job.getProgress(),
            job.getMessage(),
            job.getErrorMessage(),
            job.getMediaId(),
            job.getUploadUrl(),
            job.getStoredFilename(),
            job.getSizeBytes(),
            job.isReused(),
            upload,
            job.getCreatedAt().toString(),
            job.getUpdatedAt().toString()
        );
    }

    private void update(String jobId, Consumer<VideoIndexJobEntity> change) {
        jobRepository.findById(jobId).ifPresent(job -> {
            change.accept(job);
            jobRepository.save(job);
        });
    }

    private void publish(String jobId) {
        jobRepository.findById(jobId).ifPresent(job ->
            realtimeEventService.publishKnowledgeChanged(job.getStatus().name(), job.getMediaId(), job.getId())
        );
    }

    private VideoIndexJobEntity requireJob(String jobId) {
        return jobRepository.findById(jobId)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "视频解析任务不存在"));
    }

    private void requireAi() {
        if (!aiProperties.isConfigured()) {
            throw new ResponseStatusException(
                HttpStatus.SERVICE_UNAVAILABLE,
                "AI 未启用，视频必须解析并写入 RAG 知识库后才能完成上传"
            );
        }
    }

    private String describe(Exception exception) {
        if (exception instanceof ResponseStatusException status && status.getReason() != null) {
            return status.getReason();
        }
        String message = exception.getMessage();
        return message == null || message.isBlank() ? exception.getClass().getSimpleName() : message;
    }

    private String newJobId() {
        return "idx-" + UUID.randomUUID().toString().replace("-", "");
    }

    private void sleep(long millis) {
        try {
            Thread.sleep(millis);
        } catch (InterruptedException exception) {
            Thread.currentThread().interrupt();
            throw new IllegalStateException("视频解析任务被中断");
        }
    }

    private String sha256(Path path) {
        try (InputStream input = Files.newInputStream(path)) {
            MessageDigest digest = MessageDigest.getInstance("SHA-256");
            byte[] buffer = new byte[64 * 1024];
            int read;
            while ((read = input.read(buffer)) >= 0) {
                if (read > 0) {
                    digest.update(buffer, 0, read);
                }
            }
            return HexFormat.of().formatHex(digest.digest());
        } catch (Exception exception) {
            throw new IllegalStateException("视频校验和计算失败", exception);
        }
    }

    private String sha256(byte[] value) {
        try {
            return HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(value));
        } catch (Exception exception) {
            throw new IllegalStateException(exception);
        }
    }
}
