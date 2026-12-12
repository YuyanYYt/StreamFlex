package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;
import java.time.Instant;

@Entity
@Table(
    name = "knowledge_documents",
    uniqueConstraints = @UniqueConstraint(name = "uk_knowledge_document_upload_url", columnNames = "upload_url")
)
public class KnowledgeDocumentEntity {

    @Id
    @Column(length = 48)
    private String id;

    @Column(name = "upload_url", length = 1000, nullable = false)
    private String uploadUrl;

    @Column(length = 64, unique = true)
    private String mediaId;

    @Column(length = 128, nullable = false)
    private String checksum;

    @Column(length = 64)
    private String evidenceVersion;

    private Long sourceGeneration;

    @Column(length = 255, nullable = false)
    private String sourceFilename;

    @Column(length = 255, nullable = false)
    private String title;

    @Column(columnDefinition = "TEXT", nullable = false)
    private String summary;

    @Column(columnDefinition = "TEXT", nullable = false)
    private String plot;

    @Column(columnDefinition = "TEXT")
    private String metadataJson;

    @Column(length = 100, nullable = false)
    private String analysisModel;

    @Column(length = 100, nullable = false)
    private String embeddingModel;

    private int embeddingDimensions;

    @Column(nullable = false)
    private double durationSeconds;

    @Column(length = 40, nullable = false)
    private String pipelineVersion;

    @Column(nullable = false, updatable = false)
    private Instant createdAt;

    @Column(nullable = false)
    private Instant updatedAt;

    protected KnowledgeDocumentEntity() {
    }

    public KnowledgeDocumentEntity(
        String id,
        String uploadUrl,
        String checksum,
        String sourceFilename,
        String title,
        String summary,
        String plot,
        String metadataJson,
        String analysisModel,
        String embeddingModel,
        int embeddingDimensions,
        double durationSeconds,
        String pipelineVersion
    ) {
        this.id = id;
        this.uploadUrl = uploadUrl;
        this.checksum = checksum;
        this.sourceFilename = sourceFilename;
        this.title = title;
        this.summary = summary;
        this.plot = plot;
        this.metadataJson = metadataJson;
        this.analysisModel = analysisModel;
        this.embeddingModel = embeddingModel;
        this.embeddingDimensions = embeddingDimensions;
        this.durationSeconds = durationSeconds;
        this.pipelineVersion = pipelineVersion;
        this.createdAt = Instant.now();
        this.updatedAt = createdAt;
    }

    public void bindToMedia(String mediaId, String title) {
        this.mediaId = mediaId;
        if (title != null && !title.isBlank()) {
            this.title = title.trim();
        }
        this.updatedAt = Instant.now();
    }

    /** Reuses an already analysed file for a new upload without calling the model again. */
    public KnowledgeDocumentEntity copyFor(String newId, String newUploadUrl, String newSourceFilename) {
        return new KnowledgeDocumentEntity(
            newId,
            newUploadUrl,
            checksum,
            newSourceFilename,
            title,
            summary,
            plot,
            metadataJson,
            analysisModel,
            embeddingModel,
            embeddingDimensions,
            durationSeconds,
            pipelineVersion
        );
    }

    public String getId() {
        return id;
    }

    public String getChecksum() {
        return checksum;
    }

    public String getEvidenceVersion() {
        return evidenceVersion;
    }

    public Long getSourceGeneration() {
        return sourceGeneration;
    }

    public void pinEvidence(String evidenceVersion, long sourceGeneration) {
        if (checksum == null || !checksum.matches("[0-9a-f]{64}")
            || evidenceVersion == null || !evidenceVersion.matches("[0-9a-f]{64}") || sourceGeneration < 0) {
            throw new IllegalArgumentException("无效的片源或剧情证据版本");
        }
        this.evidenceVersion = evidenceVersion;
        this.sourceGeneration = sourceGeneration;
    }

    public String getSourceFilename() {
        return sourceFilename;
    }

    public double getDurationSeconds() {
        return durationSeconds;
    }

    public String getPipelineVersion() {
        return pipelineVersion;
    }

    public Instant getUpdatedAt() {
        return updatedAt;
    }

    public String getUploadUrl() {
        return uploadUrl;
    }

    public String getMediaId() {
        return mediaId;
    }

    public String getTitle() {
        return title;
    }

    public String getSummary() {
        return summary;
    }

    public String getPlot() {
        return plot;
    }

    public String getMetadataJson() {
        return metadataJson;
    }

    public String getAnalysisModel() {
        return analysisModel;
    }

    public String getEmbeddingModel() {
        return embeddingModel;
    }

    public int getEmbeddingDimensions() {
        return embeddingDimensions;
    }
}
