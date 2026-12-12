package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;

/**
 * One asynchronous "understand, chunk, embed and store" run for an uploaded
 * or already published video.
 */
@Entity
@Table(name = "video_index_jobs")
public class VideoIndexJobEntity {

    @Id
    @Column(length = 40)
    private String id;

    @Column(length = 1000, nullable = false)
    private String uploadUrl;

    @Column(length = 64)
    private String mediaId;

    @Column(length = 255, nullable = false)
    private String sourceFilename;

    @Column(length = 255, nullable = false)
    private String storedFilename;

    @Column(length = 100)
    private String contentType;

    @Column(nullable = false)
    private long sizeBytes;

    @Column(length = 128)
    private String checksum;

    @Enumerated(EnumType.STRING)
    @Column(length = 20, nullable = false)
    private VideoIndexStatus status;

    @Column(length = 24, nullable = false)
    private String stage;

    @Column(nullable = false)
    private int progress;

    @Column(length = 255)
    private String message;

    @Column(length = 1000)
    private String errorMessage;

    @Column(length = 48)
    private String knowledgeId;

    @Column(nullable = false)
    private boolean reused;

    @Column(nullable = false)
    private boolean ownsFile;

    @Column(nullable = false, updatable = false)
    private Instant createdAt;

    @Column(nullable = false)
    private Instant updatedAt;

    @Column(nullable = false)
    private long sourceGeneration;

    // A manual retry creates a fresh job and therefore a fresh business key.
    @Column(nullable = false)
    private int attempt = 1;

    private Instant deadlineAt;

    @Column(length = 128)
    private String storyJobId;

    @Column(length = 128)
    private String catalogJobId;

    @Column(length = 16)
    private String remotePhase;

    @Column(length = 16)
    private String cleanupState;

    @Column(nullable = false)
    private int recoveryAttempts;

    public void prepare(long generation, Instant deadline) {
        if (status != VideoIndexStatus.QUEUED || deadlineAt != null) throw new IllegalStateException("任务已经初始化");
        sourceGeneration = generation;
        deadlineAt = deadline;
    }

    public long getSourceGeneration() { return sourceGeneration; }
    public int getAttempt() { return attempt; }
    public Instant getDeadlineAt() { return deadlineAt; }
    public String getRemotePhase() { return remotePhase; }
    public String getCleanupState() { return cleanupState; }
    public int getRecoveryAttempts() { return recoveryAttempts; }
    public boolean isRecovering() { return "CANCELLING".equals(stage) || "RECONCILING".equals(stage); }

    public String clientKey(String phase) { return id + "-" + attempt + "-" + phase; }

    public String remoteJobId() {
        return "story".equals(remotePhase) ? storyJobId : catalogJobId;
    }

    public void recordDispatch(String phase, String key) {
        if (status.isFinished() || isRecovering()) throw new IllegalStateException("任务已停止");
        remotePhase = phase;
        if ("story".equals(phase)) storyJobId = key;
        else if ("catalog".equals(phase)) catalogJobId = key;
        else throw new IllegalArgumentException("未知解析阶段");
        updatedAt = Instant.now();
    }

    public void beginRecovery(String reason, boolean cancelling) {
        if (status.isFinished()) return;
        status = VideoIndexStatus.RUNNING;
        stage = cancelling ? "CANCELLING" : "RECONCILING";
        message = cancelling ? "正在停止解析" : "正在核对任务状态";
        errorMessage = truncate(reason, 1000);
        updatedAt = Instant.now();
    }

    public void recordRecoveryAttempt() {
        if (isRecovering()) recoveryAttempts++;
    }

    public void recordCleanup(String state) {
        if (status != VideoIndexStatus.FAILED || !ownsFile) throw new IllegalStateException("不可回收此任务的文件");
        cleanupState = state;
        updatedAt = Instant.now();
    }

    protected VideoIndexJobEntity() {
    }

    public VideoIndexJobEntity(
        String id,
        String uploadUrl,
        String mediaId,
        String sourceFilename,
        String storedFilename,
        String contentType,
        long sizeBytes,
        boolean ownsFile
    ) {
        this.id = id;
        this.uploadUrl = uploadUrl;
        this.mediaId = mediaId;
        this.sourceFilename = truncate(sourceFilename, 255);
        this.storedFilename = truncate(storedFilename, 255);
        this.contentType = truncate(contentType, 100);
        this.sizeBytes = sizeBytes;
        this.ownsFile = ownsFile;
        this.status = VideoIndexStatus.QUEUED;
        this.stage = "QUEUED";
        this.progress = 0;
        this.message = "等待解析";
        this.createdAt = Instant.now();
        this.updatedAt = createdAt;
    }

    public void markProgress(String stage, int progress, String message) {
        if (status.isFinished() || isRecovering()) return;
        this.status = VideoIndexStatus.RUNNING;
        this.stage = truncate(stage, 24);
        this.progress = Math.max(this.progress, Math.max(0, Math.min(progress, 99)));
        this.message = truncate(message, 255);
        this.updatedAt = Instant.now();
    }

    public void markChecksum(String checksum) {
        if (status.isFinished() || isRecovering()) return;
        this.checksum = checksum;
        this.updatedAt = Instant.now();
    }

    public void markReady(String knowledgeId, boolean reused, String message) {
        if (status.isFinished() || isRecovering()) return;
        this.status = VideoIndexStatus.READY;
        this.stage = "DONE";
        this.progress = 100;
        this.knowledgeId = knowledgeId;
        this.reused = reused;
        this.message = truncate(message, 255);
        this.errorMessage = null;
        this.updatedAt = Instant.now();
    }

    public void markFailed(String errorMessage) {
        if (status.isFinished()) return;
        this.status = VideoIndexStatus.FAILED;
        this.stage = "FAILED";
        this.message = "视频解析失败";
        this.errorMessage = truncate(errorMessage, 1000);
        this.updatedAt = Instant.now();
    }

    private static String truncate(String value, int maxLength) {
        if (value == null) {
            return null;
        }
        return value.length() <= maxLength ? value : value.substring(0, maxLength);
    }

    public String getId() {
        return id;
    }

    public String getUploadUrl() {
        return uploadUrl;
    }

    public String getMediaId() {
        return mediaId;
    }

    public String getSourceFilename() {
        return sourceFilename;
    }

    public String getStoredFilename() {
        return storedFilename;
    }

    public String getContentType() {
        return contentType;
    }

    public long getSizeBytes() {
        return sizeBytes;
    }

    public String getChecksum() {
        return checksum;
    }

    public VideoIndexStatus getStatus() {
        return status;
    }

    public String getStage() {
        return stage;
    }

    public int getProgress() {
        return progress;
    }

    public String getMessage() {
        return message;
    }

    public String getErrorMessage() {
        return errorMessage;
    }

    public String getKnowledgeId() {
        return knowledgeId;
    }

    public boolean isReused() {
        return reused;
    }

    public boolean isOwnsFile() {
        return ownsFile;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }

    public Instant getUpdatedAt() {
        return updatedAt;
    }
}
