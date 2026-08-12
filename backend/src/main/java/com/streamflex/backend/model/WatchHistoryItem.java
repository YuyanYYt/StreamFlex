package com.streamflex.backend.model;

import com.fasterxml.jackson.annotation.JsonCreator;
import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.persistence.Column;
import jakarta.persistence.Embeddable;
import java.time.Instant;
import java.util.Objects;

@Embeddable
public class WatchHistoryItem {

    @Column(name = "media_id", length = 64, nullable = false)
    private String mediaId;

    @Column(name = "progress_seconds", nullable = false)
    private double progressSeconds;

    @Column(name = "duration_seconds", nullable = false)
    private double durationSeconds;

    @Column(name = "progress_percent", nullable = false)
    private double progressPercent;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    protected WatchHistoryItem() {
    }

    @JsonCreator
    public WatchHistoryItem(
        @JsonProperty("mediaId") String mediaId,
        @JsonProperty("progressSeconds") double progressSeconds,
        @JsonProperty("durationSeconds") double durationSeconds,
        @JsonProperty("progressPercent") double progressPercent,
        @JsonProperty("updatedAt") Instant updatedAt
    ) {
        this.mediaId = mediaId;
        this.progressSeconds = progressSeconds;
        this.durationSeconds = durationSeconds;
        this.progressPercent = progressPercent;
        this.updatedAt = updatedAt;
    }

    public String mediaId() {
        return mediaId;
    }

    public double progressSeconds() {
        return progressSeconds;
    }

    public double durationSeconds() {
        return durationSeconds;
    }

    public double progressPercent() {
        return progressPercent;
    }

    public Instant updatedAt() {
        return updatedAt;
    }

    @Override
    public boolean equals(Object object) {
        if (this == object) {
            return true;
        }
        if (!(object instanceof WatchHistoryItem that)) {
            return false;
        }
        return Objects.equals(mediaId, that.mediaId);
    }

    @Override
    public int hashCode() {
        return Objects.hash(mediaId);
    }
}
