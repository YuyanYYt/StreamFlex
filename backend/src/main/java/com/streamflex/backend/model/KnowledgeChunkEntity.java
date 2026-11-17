package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

@Entity
@Table(name = "knowledge_chunks")
public class KnowledgeChunkEntity {

    @Id
    @Column(length = 56)
    private String id;

    @Column(length = 48, nullable = false)
    private String knowledgeId;

    @Column(length = 64)
    private String mediaId;

    @Column(nullable = false)
    private int sequenceNumber;

    private double startSeconds;
    private double endSeconds;

    @Column(length = 255, nullable = false)
    private String title;

    @Column(columnDefinition = "TEXT", nullable = false)
    private String content;

    @Column(columnDefinition = "TEXT", nullable = false)
    private String embeddingJson;

    @Column(length = 100, nullable = false)
    private String embeddingModel;

    private int embeddingDimensions;

    @Column(length = 24, nullable = false)
    private String chunkType;

    @Column(columnDefinition = "TEXT")
    private String keywordsJson;

    protected KnowledgeChunkEntity() {
    }

    public KnowledgeChunkEntity(
        String id,
        String knowledgeId,
        int sequenceNumber,
        double startSeconds,
        double endSeconds,
        String title,
        String content,
        String embeddingJson,
        String embeddingModel,
        int embeddingDimensions,
        String chunkType,
        String keywordsJson
    ) {
        this.id = id;
        this.knowledgeId = knowledgeId;
        this.sequenceNumber = sequenceNumber;
        this.startSeconds = startSeconds;
        this.endSeconds = endSeconds;
        this.title = title;
        this.content = content;
        this.embeddingJson = embeddingJson;
        this.embeddingModel = embeddingModel;
        this.embeddingDimensions = embeddingDimensions;
        this.chunkType = chunkType;
        this.keywordsJson = keywordsJson;
    }

    /** Copies this chunk under another knowledge document (same file, new upload). */
    public KnowledgeChunkEntity copyFor(String newId, String newKnowledgeId) {
        return new KnowledgeChunkEntity(
            newId,
            newKnowledgeId,
            sequenceNumber,
            startSeconds,
            endSeconds,
            title,
            content,
            embeddingJson,
            embeddingModel,
            embeddingDimensions,
            chunkType,
            keywordsJson
        );
    }

    public String getChunkType() {
        return chunkType;
    }

    public String getKeywordsJson() {
        return keywordsJson;
    }

    public void bindToMedia(String mediaId) {
        this.mediaId = mediaId;
    }

    public String getId() {
        return id;
    }

    public String getKnowledgeId() {
        return knowledgeId;
    }

    public String getMediaId() {
        return mediaId;
    }

    public int getSequenceNumber() {
        return sequenceNumber;
    }

    public double getStartSeconds() {
        return startSeconds;
    }

    public double getEndSeconds() {
        return endSeconds;
    }

    public String getTitle() {
        return title;
    }

    public String getContent() {
        return content;
    }

    public String getEmbeddingJson() {
        return embeddingJson;
    }

    public String getEmbeddingModel() {
        return embeddingModel;
    }

    public int getEmbeddingDimensions() {
        return embeddingDimensions;
    }
}
