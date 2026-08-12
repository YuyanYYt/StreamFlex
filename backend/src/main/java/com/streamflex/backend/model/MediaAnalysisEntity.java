package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.Version;
import java.time.Instant;

@Entity
@Table(name = "media_analyses")
public class MediaAnalysisEntity {

    @Id
    @Column(length = 64)
    private String mediaId;

    @Enumerated(EnumType.STRING)
    @Column(length = 20, nullable = false)
    private MediaAnalysisStatus status;

    @Column(columnDefinition = "TEXT")
    private String summary;

    @Column(columnDefinition = "TEXT")
    private String plot;

    @Column(columnDefinition = "TEXT")
    private String genresJson;

    @Column(columnDefinition = "TEXT")
    private String tagsJson;

    @Column(columnDefinition = "TEXT")
    private String charactersJson;

    @Column(columnDefinition = "TEXT")
    private String safetyNotesJson;

    @Column(length = 100)
    private String model;

    @Column(length = 32)
    private String samplingMode;

    private int sampledFrames;

    @Column(length = 1000)
    private String errorMessage;

    @Column(nullable = false)
    private Instant updatedAt;

    @Version
    private long version;

    protected MediaAnalysisEntity() {
    }

    public MediaAnalysisEntity(String mediaId) {
        this.mediaId = mediaId;
        markQueued();
    }

    public void markQueued() {
        status = MediaAnalysisStatus.QUEUED;
        errorMessage = null;
        updatedAt = Instant.now();
    }

    public void markProcessing() {
        status = MediaAnalysisStatus.PROCESSING;
        errorMessage = null;
        updatedAt = Instant.now();
    }

    public void markCompleted(
        String summary,
        String plot,
        String genresJson,
        String tagsJson,
        String charactersJson,
        String safetyNotesJson,
        String model,
        String samplingMode,
        int sampledFrames
    ) {
        this.status = MediaAnalysisStatus.COMPLETED;
        this.summary = summary;
        this.plot = plot;
        this.genresJson = genresJson;
        this.tagsJson = tagsJson;
        this.charactersJson = charactersJson;
        this.safetyNotesJson = safetyNotesJson;
        this.model = model;
        this.samplingMode = samplingMode;
        this.sampledFrames = sampledFrames;
        this.errorMessage = null;
        this.updatedAt = Instant.now();
    }

    public void markFailed(String errorMessage) {
        this.status = MediaAnalysisStatus.FAILED;
        this.errorMessage = errorMessage;
        this.updatedAt = Instant.now();
    }

    public String getMediaId() {
        return mediaId;
    }

    public MediaAnalysisStatus getStatus() {
        return status;
    }

    public String getSummary() {
        return summary;
    }

    public String getPlot() {
        return plot;
    }

    public String getGenresJson() {
        return genresJson;
    }

    public String getTagsJson() {
        return tagsJson;
    }

    public String getCharactersJson() {
        return charactersJson;
    }

    public String getSafetyNotesJson() {
        return safetyNotesJson;
    }

    public String getModel() {
        return model;
    }

    public String getSamplingMode() {
        return samplingMode;
    }

    public int getSampledFrames() {
        return sampledFrames;
    }

    public String getErrorMessage() {
        return errorMessage;
    }

    public Instant getUpdatedAt() {
        return updatedAt;
    }
}
