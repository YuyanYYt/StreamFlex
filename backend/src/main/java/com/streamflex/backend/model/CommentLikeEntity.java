package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;

@Entity
@Table(
    name = "comment_likes",
    uniqueConstraints = @UniqueConstraint(
        name = "uk_comment_like_comment_user",
        columnNames = {"comment_id", "user_id"}
    )
)
public class CommentLikeEntity {

    @Id
    @Column(length = 180)
    private String id;

    @Column(name = "comment_id", length = 64, nullable = false)
    private String commentId;

    @Column(name = "user_id", length = 32, nullable = false)
    private String userId;

    protected CommentLikeEntity() {
    }

    public CommentLikeEntity(String commentId, String userId) {
        this.id = commentId + "::" + userId;
        this.commentId = commentId;
        this.userId = userId;
    }

    public String getCommentId() {
        return commentId;
    }

    public String getUserId() {
        return userId;
    }
}
