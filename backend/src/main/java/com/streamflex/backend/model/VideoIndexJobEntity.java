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
        this.status = VideoIndexStatus.RUNNING;
        this.stage = truncate(stage, 24);
        this.progress = Math.max(this.progress, Math.max(0, Math.min(progress, 99)));
        this.message = truncate(message, 255);
        this.updatedAt = Instant.now();
    }

    public void markChecksum(String checksum) {
        this.checksum = checksum;
        this.updatedAt = Instant.now();
    }

    public void markReady(String knowledgeId, boolean reused, String message) {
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
