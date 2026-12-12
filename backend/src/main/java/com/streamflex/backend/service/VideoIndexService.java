package com.streamflex.backend.service;

import com.streamflex.backend.config.AiProperties;
import com.streamflex.backend.dto.UploadResponse;
import com.streamflex.backend.dto.VideoIndexJobView;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.VideoIndexJobEntity;
import com.streamflex.backend.model.VideoIndexStatus;
import com.streamflex.backend.repository.MediaRecordRepository;
import com.streamflex.backend.repository.VideoIndexJobRepository;
import jakarta.annotation.PostConstruct;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import java.util.concurrent.RejectedExecutionException;
import java.util.function.Consumer;
import java.util.function.Function;
import java.util.Objects;
import org.springframework.http.HttpHeaders;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.transaction.support.TransactionSynchronization;
import org.springframework.transaction.support.TransactionSynchronizationManager;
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
import org.springframework.transaction.support.TransactionOperations;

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
    private final MediaRecordRepository mediaRepository;
    private final TransactionOperations transactions;
    private final FileStorageService fileStorageService;
    private final RagKnowledgeService ragKnowledgeService;
    private final AiAgentClient aiAgentClient;
    private final AiProperties aiProperties;
    private final MediaSourceResolver mediaSourceResolver;
    private final RealtimeEventService realtimeEventService;
    private final ThreadPoolTaskExecutor executor;
    private final VideoPosterService posters;

    public VideoIndexService(
        VideoIndexJobRepository jobRepository,
        MediaRecordRepository mediaRepository,
        TransactionOperations transactions,
        FileStorageService fileStorageService,
        RagKnowledgeService ragKnowledgeService,
        AiAgentClient aiAgentClient,
        AiProperties aiProperties,
        MediaSourceResolver mediaSourceResolver,
        RealtimeEventService realtimeEventService,
        VideoPosterService posters,
        @Qualifier("videoAnalysisExecutor") ThreadPoolTaskExecutor executor
    ) {
        this.jobRepository = jobRepository;
        this.mediaRepository = mediaRepository;
        this.transactions = transactions;
        this.fileStorageService = fileStorageService;
        this.ragKnowledgeService = ragKnowledgeService;
        this.aiAgentClient = aiAgentClient;
        this.aiProperties = aiProperties;
        this.mediaSourceResolver = mediaSourceResolver;
        this.realtimeEventService = realtimeEventService;
        this.executor = executor;
        this.posters = posters;
    }

    /** A lost Java worker does not establish that the remote worker stopped reading the file. */
    @PostConstruct
    void failInterruptedJobs() {
        jobRepository.findByStatusIn(List.of(VideoIndexStatus.QUEUED, VideoIndexStatus.RUNNING))
            .forEach(job -> {
                String reason = "服务重启导致解析中断，请重新上传或重建知识库";
                if (job.getRemotePhase() == null) fail(job.getId(), reason, false);
                else revoke(job.getId(), reason, false);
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
        job.prepare(0, deadline());
        jobRepository.save(job);
        String localPath = stored.path().toAbsolutePath().normalize().toString();
        try {
            executor.execute(() -> run(job.getId(), sourceFilename, "", "", localPath, false, null));
        } catch (RejectedExecutionException exception) {
            fail(job.getId(), "视频解析队列已满", true);
            throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS, "视频解析队列已满，请稍后重试");
        }
        return toView(job);
    }

    /** Rebuilds the knowledge of an existing media item from its current video. */
    public record SavedSourceJob(String jobId, MediaItem media) {}

    /** Join the film-save transaction so leaving the editor cannot drop the job. */
    @Transactional
    public SavedSourceJob registerSavedSource(MediaItem media) {
        String filename = media.videoUrl().substring(media.videoUrl().lastIndexOf('/') + 1);
        var job = new VideoIndexJobEntity(newJobId(), "media:" + media.id(), media.id(), media.title(),
            filename, null, 0, false);
        reserve(media, job);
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
            fail(event.jobId(), describe(exception), true);
        }
    }

    private Instant deadline() {
        return Instant.now().plus(Duration.ofMinutes(Math.max(1, aiProperties.getIndexTimeoutMinutes())));
    }

    private void reserve(MediaItem media, VideoIndexJobEntity job) {
        var row = mediaRepository.findLockedById(media.id()).orElseThrow(VideoIndexService::staleSource);
        if (!Objects.equals(row.toModel().videoUrl(), media.videoUrl())) throw staleSource();
        if (row.getActiveIndexJobId() != null) {
            jobRepository.findLockedById(row.getActiveIndexJobId())
                .filter(previous -> !previous.getStatus().isFinished() && !previous.isRecovering())
                .ifPresent(previous -> {
                    throw new ResponseStatusException(HttpStatus.CONFLICT, "该影片的知识库正在构建中");
                });
        }
        job.prepare(row.getSourceGeneration(), deadline());
        row.assignIndexJob(job.getId());
    }

    /** Called in the editor's transaction before accepting an uploaded file. Legacy uploads may have no job. */
    @Transactional(propagation = Propagation.MANDATORY)
    public void lockUploadForBinding(String url) {
        for (var owner : jobRepository.findByUploadUrlAndOwnsFileTrue(url)) {
            if (owner.getStatus() != VideoIndexStatus.READY || owner.getCleanupState() != null) {
                throw new ResponseStatusException(HttpStatus.CONFLICT, "该上传尚未就绪或已进入回收流程");
            }
        }
    }

    public VideoIndexJobView submitReindex(String mediaId, boolean force) {
        requireAi();
        MediaItem media = mediaRepository.findById(mediaId)
            .orElseThrow(() -> new ResponseStatusException(HttpStatus.NOT_FOUND, "内容不存在")).toModel();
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
        transactions.executeWithoutResult(status -> {
            reserve(media, job);
            jobRepository.save(job);
        });
        try {
            executor.execute(() -> run(
                job.getId(), media.title(), media.description(), source.remoteUrl(), source.localPath(), force, media.videoUrl()
            ));
        } catch (RejectedExecutionException exception) {
            fail(job.getId(), "视频解析队列已满", true);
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
        Instant deadline = deadline();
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
            if (!Instant.now().isBefore(deadline) || expired(job)) {
                throw new ResponseStatusException(HttpStatus.GATEWAY_TIMEOUT, "视频解析等待超时，可按任务号继续查询") {
                    @Override
                    public HttpHeaders getHeaders() {
                        var headers = new HttpHeaders();
                        headers.set("X-Video-Index-Job-Id", jobId);
                        return headers;
                    }
                };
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
        var job = requireJob(jobId);
        boolean dispatched = false;
        try {
            if (job.getStatus() != VideoIndexStatus.QUEUED) return;
            remainingSeconds(job);
            aiAgentClient.requireCandidateProtocol();
            String storyKey = prepareDispatch(job, expectedVideoUrl, "story");
            if (storyKey == null) return;
            var previous = job.getMediaId() == null || force ? null
                : ragKnowledgeService.publicationForMedia(job.getMediaId()).orElse(null);
            dispatched = true;
            var story = aiAgentClient.submitStoryIndexJob(new AiAgentClient.AgentStoryIndexRequest(
                title, localPath, remoteUrl, force, storyKey, remainingSeconds(job),
                previous == null ? null : previous.sourceSha256(), previous == null ? null : previous.evidenceVersion()));
            var publication = awaitAgent(job, story, "story", aiAgentClient::getStoryIndexJob, 2, 82);
            dispatched = false;
            String checksum = publication.sourceSha256();
            String version = publication.evidenceVersion();
            if (checksum == null || !checksum.matches("[0-9a-f]{64}") || version == null || !version.matches("[0-9a-f]{64}")
                    || (!localPath.isEmpty() && !checksum.equals(MediaSourceResolver.sha256(Path.of(localPath))))) {
                throw new IllegalStateException("剧情建库回执与当前片源不匹配");
            }
            if (update(jobId, current -> {
                current.markChecksum(checksum);
                current.markProgress("FUSION", 82, "剧情证据已生成，正在准备影片简介与章节");
            }) == null) return;

            if (!force) {
                remainingSeconds(job);
                var probe = aiAgentClient.vectorize(List.of("知识库向量空间探测"));
                posters.prepareReuse(expectedVideoUrl == null ? job.getUploadUrl() : expectedVideoUrl,
                    checksum, version, probe);
                if (commitIndexResult(job, expectedVideoUrl, version, checksum, probe, null)) return;
            }

            String catalogKey = prepareDispatch(job, expectedVideoUrl, "catalog");
            dispatched = true;
            var catalog = aiAgentClient.submitIndexJob(new AiAgentClient.AgentIndexVideoRequest(
                jobId, title, description == null ? "" : description, remoteUrl, localPath,
                aiProperties.getVideoAnalysisFps(), version, checksum, catalogKey, remainingSeconds(job)));
            var receipt = awaitAgent(job, catalog, "catalog", aiAgentClient::getIndexJob, 82, 96);
            dispatched = false;
            if (receipt.result() == null || !checksum.equals(receipt.sourceSha256()) || !version.equals(receipt.evidenceVersion())) {
                throw new IllegalStateException("影片资料回执与剧情证据不匹配");
            }
            if (update(jobId, current -> current.markProgress("POSTER", 97, "根据看点与章节选取视频封面")) == null) return;
            posters.prepareIndex(expectedVideoUrl == null ? job.getUploadUrl() : expectedVideoUrl, checksum, receipt.result());
            if (update(jobId, current -> current.markProgress("STORING", 98, "写入 RAG 知识库")) == null) return;
            commitIndexResult(job, expectedVideoUrl, version, checksum, null, receipt.result());
        } catch (Exception exception) {
            String message = describe(exception);
            log.warn("Video index job {} failed: {}", jobId, message);
            if (dispatched && !(exception instanceof AgentReportedFailure)) {
                var revoked = revoke(jobId, message, expired(job));
                if (revoked != null) reconcile(revoked);
            } else {
                fail(jobId, message, true);
            }
        }
    }

    private static boolean expired(VideoIndexJobEntity job) {
        return job.getDeadlineAt() != null && !Instant.now().isBefore(job.getDeadlineAt());
    }

    private static long remainingSeconds(VideoIndexJobEntity job) {
        if (expired(job)) throw new IllegalStateException("视频解析超过时限，请重试建库");
        return Math.min(604800, Math.max(1, Duration.between(Instant.now(), job.getDeadlineAt()).toSeconds()));
    }

    private static IllegalStateException staleSource() {
        return new IllegalStateException("视频已被替换或删除，本次知识库结果已作废，请为当前视频重新构建");
    }

    /** Always lock media before job, then knowledge. No network work is done under these locks. */
    private VideoIndexJobEntity lockCurrent(VideoIndexJobEntity expected, String url) {
        if (expected.getMediaId() != null) {
            var media = mediaRepository.findLockedById(expected.getMediaId()).orElseThrow(VideoIndexService::staleSource);
            if (!Objects.equals(media.toModel().videoUrl(), url) || media.getSourceGeneration() != expected.getSourceGeneration()
                    || !expected.getId().equals(media.getActiveIndexJobId())) throw staleSource();
        }
        var job = jobRepository.findLockedById(expected.getId()).orElseThrow(VideoIndexService::staleSource);
        if (job.getStatus().isFinished() || job.isRecovering() || job.getAttempt() != expected.getAttempt()
                || job.getSourceGeneration() != expected.getSourceGeneration()) throw staleSource();
        remainingSeconds(job);
        return job;
    }

    private String prepareDispatch(VideoIndexJobEntity expected, String url, String phase) {
        return transactions.execute(status -> {
            var job = lockCurrent(expected, url);
            boolean story = "story".equals(phase);
            if (story && job.getStatus() != VideoIndexStatus.QUEUED) return null;
            if (!story && !"FUSION".equals(job.getStage())) throw staleSource();
            String key = job.clientKey(phase);
            job.recordDispatch(phase, key); // Durable even if the POST response is lost.
            job.markProgress(story ? "STORY_SOURCE" : "CATALOG", story ? 2 : 82,
                story ? "建立多模态剧情证据库" : "生成影片资料");
            return key;
        });
    }

    private boolean commitIndexResult(VideoIndexJobEntity expected, String url, String version, String checksum,
            AiAgentClient.AgentVectorizeResponse probe, AiAgentClient.AgentIndexVideoResponse result) {
        boolean reuse = probe != null;
        if (url != null && (url.startsWith("https://") || url.startsWith("http://"))
                && mediaSourceResolver.remoteSnapshot(url, checksum) == null) {
            throw new IllegalStateException("无法读取本次剧情证据对应的原片快照");
        }
        return Boolean.TRUE.equals(transactions.execute(status -> {
            var job = lockCurrent(expected, url);
            if (job.getStatus() != VideoIndexStatus.RUNNING || !checksum.equals(job.getChecksum())
                    || !(reuse ? "FUSION" : "STORING").equals(job.getStage())) throw staleSource();
            var knowledge = reuse
                ? ragKnowledgeService.reuseByChecksum(job.getUploadUrl(), job.getSourceFilename(), checksum,
                    probe.model(), probe.dimensions(), job.getMediaId(), version, job.getSourceGeneration()).orElse(null)
                : ragKnowledgeService.persistIndexResult(job.getUploadUrl(), job.getSourceFilename(), checksum, result,
                    job.getMediaId(), version, job.getSourceGeneration());
            if (knowledge == null) return false;
            if (job.getMediaId() != null) {
                var media = mediaRepository.findLockedById(job.getMediaId()).orElseThrow(VideoIndexService::staleSource);
                ragKnowledgeService.bindToMedia(job.getUploadUrl(), job.getMediaId(), media.toModel().title(), job.getSourceGeneration());
                posters.applyIndexedPoster(job.getMediaId(), url, checksum);
            }
            job.markReady(knowledge.knowledgeId(), reuse, reuse ? "已复用相同视频的影片资料" : "剧情证据库和影片资料均已就绪");
            jobRepository.flush();
            remainingSeconds(job);
            notifyAfterCommit(job);
            return true;
        }));
    }

    private static final class AgentReportedFailure extends IllegalStateException {
        AgentReportedFailure(String message) {
            super(message);
        }
    }

    private AiAgentClient.AgentIndexJobResponse awaitAgent(
        VideoIndexJobEntity job, AiAgentClient.AgentIndexJobResponse submission, String phase,
        Function<String, AiAgentClient.AgentIndexJobResponse> getJob, int startProgress, int endProgress
    ) {
        String jobId = job.getId();
        if (submission == null) throw new IllegalStateException("AI Agent 未确认任务提交");
        String agentJobId = submission.jobId();
        if (agentJobId == null || agentJobId.isBlank() || agentJobId.length() > 128
                || update(jobId, current -> current.recordDispatch(phase, agentJobId)) == null) throw staleSource();
        int failures = 0;
        while (!expired(job)) {
            long budgetMillis = Duration.between(Instant.now(), job.getDeadlineAt()).toMillis();
            sleep(Math.max(1, Math.min(budgetMillis, Math.max(200, aiProperties.getIndexPollIntervalMillis()))));
            remainingSeconds(job);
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
            if (!agentJobId.equals(state.jobId())) throw new IllegalStateException("Agent 任务回执不匹配");
            if (state.succeeded()) {
                return state;
            }
            if (state.failed()) {
                throw new AgentReportedFailure(
                    state.error() == null || state.error().isBlank() ? "AI Agent 解析失败" : state.error()
                );
            }
            if ("CANCELLING".equals(state.stage()) || "RECONCILING".equals(state.stage())) {
                throw new IllegalStateException("AI Agent 正在停止任务");
            }
            int progress = startProgress + (int) Math.round(
                (endProgress - startProgress) * Math.max(0, Math.min(state.progress(), 100)) / 100.0
            );
            if (update(jobId, current -> current.markProgress(state.stage(), progress, state.message())) == null) {
                throw new IllegalStateException("解析任务已结束或不存在");
            }
        }
        throw new IllegalStateException("视频解析超过 " + aiProperties.getIndexTimeoutMinutes() + " 分钟，请重试建库");
    }

    private VideoIndexJobView toView(VideoIndexJobEntity job) {
        UploadResponse upload = null;
        if (job.getStatus() == VideoIndexStatus.READY) {
            upload = ragKnowledgeService.describeUpload(job.getUploadUrl(), job.isReused())
                .filter(knowledge -> Objects.equals(job.getKnowledgeId(), knowledge.knowledgeId()))
                .map(knowledge -> new UploadResponse(
                    job.getUploadUrl().startsWith("media:") ? mediaRepository.findById(job.getMediaId())
                        .map(row -> row.toModel().videoUrl()).orElse(job.getUploadUrl()) : job.getUploadUrl(),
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
                    knowledge.suggestion(),
                    fileStorageService.automaticPoster(job.getChecksum())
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

    private VideoIndexJobEntity update(String jobId, Consumer<VideoIndexJobEntity> change) {
        return transactions.execute(status -> {
            var job = jobRepository.findLockedById(jobId).orElse(null);
            if (job == null || job.getStatus().isFinished() || job.isRecovering()) return null;
            remainingSeconds(job);
            change.accept(job);
            return job;
        });
    }

    private VideoIndexJobEntity revoke(String jobId, String reason, boolean cancelling) {
        return transactions.execute(status -> {
            var job = jobRepository.findLockedById(jobId).orElse(null);
            if (job == null || job.getStatus().isFinished()) return null;
            if (!job.isRecovering()) job.beginRecovery(reason, cancelling);
            return job;
        });
    }

    @Scheduled(initialDelay = 15000, fixedDelay = 30000)
    void recoverPendingJobs() {
        for (var job : jobRepository.findByStatusIn(List.of(VideoIndexStatus.QUEUED, VideoIndexStatus.RUNNING))) {
            try {
                if (job.isRecovering()) reconcile(job);
                else if (expired(job)) {
                    var revoked = revoke(job.getId(), "视频解析超过时限，请重试建库", true);
                    if (revoked != null) reconcile(revoked);
                }
            } catch (RuntimeException error) {
                log.warn("Could not reconcile video index job {}", job.getId(), error);
            }
        }
        jobRepository.findByCleanupState("PENDING").forEach(job -> reclaim(job.getId()));
    }

    private void reconcile(VideoIndexJobEntity job) {
        if (job.getRemotePhase() == null) {
            fail(job.getId(), job.getErrorMessage(), false);
            return;
        }
        String remoteId = job.remoteJobId();
        try {
            var response = "story".equals(job.getRemotePhase())
                ? aiAgentClient.cancelStoryIndexJob(remoteId) : aiAgentClient.cancelIndexJob(remoteId);
            if (response != null && remoteId.equals(response.jobId())) {
                if (response.failed() || response.succeeded()) {
                    // A late success proves exit, never eligibility for publication.
                    fail(job.getId(), job.getErrorMessage(), true);
                    return;
                }
                revokeForRetry(job.getId(), true);
                return;
            }
        } catch (AiAgentClient.AgentUnavailableException error) {
            log.warn("Worker exit unconfirmed for job {}", job.getId());
        }
        revokeForRetry(job.getId(), false);
    }

    private void revokeForRetry(String id, boolean acknowledged) {
        transactions.executeWithoutResult(status -> jobRepository.findLockedById(id)
            .filter(VideoIndexJobEntity::isRecovering).ifPresent(current -> {
                current.beginRecovery(current.getErrorMessage(), acknowledged);
                if (!acknowledged) current.recordRecoveryAttempt();
                if (current.getRecoveryAttempts() >= MAX_POLL_FAILURES) {
                    current.markFailed("无法确认远端任务已停止，原片已保留。请核对后重试");
                    if (current.isOwnsFile()) current.recordCleanup("RETAINED");
                    notifyAfterCommit(current);
                }
            }));
    }

    private void fail(String jobId, String message, boolean workerStopped) {
        boolean pending = Boolean.TRUE.equals(transactions.execute(status -> {
            var job = jobRepository.findLockedById(jobId).orElse(null);
            if (job == null || job.getStatus().isFinished()) return false;
            job.markFailed(message);
            if (job.isOwnsFile()) job.recordCleanup(workerStopped ? "PENDING" : "RETAINED");
            notifyAfterCommit(job);
            return "PENDING".equals(job.getCleanupState());
        }));
        if (pending) reclaim(jobId);
    }

    /** The committed tombstone blocks new bindings even across a process crash or an I/O failure. */
    private void reclaim(String jobId) {
        try {
            transactions.executeWithoutResult(status -> {
                var job = jobRepository.findLockedById(jobId).orElse(null);
                if (job == null || job.getStatus() != VideoIndexStatus.FAILED || !job.isOwnsFile()
                        || !"PENDING".equals(job.getCleanupState())) return;
                String url = job.getUploadUrl();
                if (job.getMediaId() != null || job.getKnowledgeId() != null
                        || !job.getStoredFilename().matches("[0-9a-f]{32}[.](mp4|webm)")
                        || !url.equals(MediaSourceResolver.UPLOADED_VIDEO_PREFIX + job.getStoredFilename())
                        || jobRepository.existsByUploadUrlAndIdNot(url, jobId)
                        || mediaRepository.existsByVideoUrl(url) || ragKnowledgeService.hasKnowledge(url)) {
                    job.recordCleanup("RETAINED");
                    log.warn("Retaining upload for job {} because ownership is not exclusive", jobId);
                    return;
                }
                fileStorageService.deleteStoredVideo(url);
                job.recordCleanup("DONE");
            });
        } catch (RuntimeException error) {
            log.warn("Upload cleanup for job {} remains pending", jobId, error);
        }
    }

    private record IndexEvent(String status, String mediaId, String jobId) {}

    private void notifyAfterCommit(VideoIndexJobEntity job) {
        var event = new IndexEvent(job.getStatus().name(), job.getMediaId(), job.getId());
        if (!TransactionSynchronizationManager.isSynchronizationActive()) {
            publishSafely(event);
            return;
        }
        TransactionSynchronizationManager.registerSynchronization(new TransactionSynchronization() {
            @Override public void afterCommit() { publishSafely(event); }
        });
    }

    private void publishSafely(IndexEvent event) {
        for (int attempt = 1; attempt <= 2; attempt++) {
            try {
                realtimeEventService.publishKnowledgeChanged(event.status(), event.mediaId(), event.jobId());
                return;
            } catch (RuntimeException error) {
                log.warn("Notification attempt {} failed for committed video index job {} ({})",
                    attempt, event.jobId(), event.status(), error);
            }
        }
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
}
