package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;

@Entity
@Table(name = "media_items")
public class MediaRecordEntity {

    @Id
    @Column(length = 64)
    private String id;

    @Column(length = 20, nullable = false)
    private String type;

    @Column(length = 200, nullable = false)
    private String title;

    @Column(length = 300, nullable = false)
    private String subtitle;

    @Column(columnDefinition = "TEXT")
    private String genresJson;

    private int releaseYear;

    @Column(length = 80)
    private String region;

    private double rating;

    @Column(length = 32)
    private String durationText;

    @Column(length = 40)
    private String quality;

    private boolean vipOnly;

    @Column(length = 1000)
    private String posterUrl;

    @Column(length = 1000)
    private String videoUrl;

    @Column(columnDefinition = "TEXT")
    private String descriptionText;

    @Column(columnDefinition = "TEXT")
    private String tagsJson;

    private double rankScore;
    private long baseViewCount;

    @Column(length = 40)
    private String publishedAt;

    @Column(length = 20)
    private String releaseDate;

    @Column(length = 80)
    private String badge;

    @Column(length = 120)
    private String creatorName;

    @Column(length = 80)
    private String creatorFollowers;

    @Enumerated(EnumType.STRING)
    @Column(length = 20, nullable = false)
    private MediaStatus status;

    @Column(length = 40)
    private String createdAt;

    @Column(length = 40)
    private String updatedAt;

    @Column(nullable = false)
    private long sourceGeneration;

    @Column(length = 40)
    private String activeIndexJobId;

    public long getSourceGeneration() { return sourceGeneration; }
    public String getActiveIndexJobId() { return activeIndexJobId; }
    public void assignIndexJob(String jobId) { activeIndexJobId = jobId; }

    protected MediaRecordEntity() {
    }

    private MediaRecordEntity(MediaItem item) {
        this.id = item.id();
        update(item);
    }

    public static MediaRecordEntity from(MediaItem item) {
        return new MediaRecordEntity(item);
    }

    public void update(MediaItem item) {
        type = item.type();
        title = item.title();
        subtitle = item.subtitle();
        genresJson = JsonListCodec.write(item.genres());
        releaseYear = item.year();
        region = item.region();
        rating = item.rating();
        durationText = item.duration();
        quality = item.quality();
        vipOnly = item.vipOnly();
        posterUrl = item.posterUrl();
        if (videoUrl != null && !videoUrl.equals(item.videoUrl())) {
            sourceGeneration++;
            activeIndexJobId = null;
        }
        videoUrl = item.videoUrl();
        descriptionText = item.description();
        tagsJson = JsonListCodec.write(item.tags());
        rankScore = item.rankScore();
        baseViewCount = item.viewCount();
        publishedAt = item.publishedAt();
        releaseDate = item.releaseDate();
        badge = item.badge();
        creatorName = item.creatorName();
        creatorFollowers = item.creatorFollowers();
        status = item.status();
        createdAt = item.createdAt();
        updatedAt = item.updatedAt();
    }

    public MediaItem toModel() {
        return new MediaItem(
            id,
            type,
            title,
            subtitle,
            JsonListCodec.read(genresJson),
            releaseYear,
            region,
            rating,
            durationText,
            quality,
            vipOnly,
            posterUrl,
            videoUrl,
            descriptionText,
            JsonListCodec.read(tagsJson),
            rankScore,
            baseViewCount,
            publishedAt,
            releaseDate,
            badge,
            creatorName,
            creatorFollowers,
            status,
            createdAt,
            updatedAt
        );
    }

    public void setPosterUrl(String url) { posterUrl = url; }

    public String getId() {
        return id;
    }
}
