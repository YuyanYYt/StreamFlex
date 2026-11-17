package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;

/** A bullet comment pinned to a playback position. */
@Entity
@Table(name = "danmaku")
public class DanmakuEntity {

    @Id
    @Column(length = 40)
    private String id;

    @Column(length = 64, nullable = false)
    private String mediaId;

    @Column(length = 32, nullable = false)
    private String userId;

    @Column(length = 80, nullable = false)
    private String nickname;

    @Column(length = 200, nullable = false)
    private String content;

    @Column(nullable = false)
    private double timeSeconds;

    @Column(length = 16, nullable = false)
    private String color;

    @Column(nullable = false, updatable = false)
    private Instant createdAt;

    protected DanmakuEntity() {
    }

    public DanmakuEntity(
        String id,
        String mediaId,
        String userId,
        String nickname,
        String content,
        double timeSeconds,
        String color
    ) {
        this.id = id;
        this.mediaId = mediaId;
        this.userId = userId;
        this.nickname = nickname;
        this.content = content;
        this.timeSeconds = timeSeconds;
        this.color = color;
        this.createdAt = Instant.now();
    }

    public String getId() {
        return id;
    }

    public String getMediaId() {
        return mediaId;
    }

    public String getUserId() {
        return userId;
    }

    public String getNickname() {
        return nickname;
    }

    public String getContent() {
        return content;
    }

    public double getTimeSeconds() {
        return timeSeconds;
    }

    public String getColor() {
        return color;
    }

    public Instant getCreatedAt() {
        return createdAt;
    }
}
