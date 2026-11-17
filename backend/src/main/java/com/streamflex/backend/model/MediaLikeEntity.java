package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;
import java.time.Instant;

@Entity
@Table(
    name = "media_likes",
    uniqueConstraints = @UniqueConstraint(
        name = "uk_media_like_media_user",
        columnNames = {"media_id", "user_id"}
    )
)
public class MediaLikeEntity {

    @Id
    @Column(length = 180)
    private String id;

    @Column(name = "media_id", length = 64, nullable = false)
    private String mediaId;

    @Column(name = "user_id", length = 32, nullable = false)
    private String userId;

    @Column(nullable = false, updatable = false)
    private Instant createdAt;

    protected MediaLikeEntity() {
    }

    public MediaLikeEntity(String mediaId, String userId) {
        this.id = idFor(mediaId, userId);
        this.mediaId = mediaId;
        this.userId = userId;
        this.createdAt = Instant.now();
    }

    public static String idFor(String mediaId, String userId) {
        return mediaId + "::" + userId;
    }

    public String getMediaId() {
        return mediaId;
    }

    public String getUserId() {
        return userId;
    }
}
