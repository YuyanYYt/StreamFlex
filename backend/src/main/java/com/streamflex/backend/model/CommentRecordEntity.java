package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;

@Entity
@Table(name = "comments")
public class CommentRecordEntity {

    @Id
    @Column(length = 64)
    private String id;

    @Column(length = 64, nullable = false)
    private String mediaId;

    @Column(length = 32, nullable = false)
    private String userId;

    @Column(length = 80, nullable = false)
    private String nickname;

    @Column(length = 2000, nullable = false)
    private String content;

    private int baseLikeCount;

    @Column(nullable = false)
    private Instant createdAt;

    @Enumerated(EnumType.STRING)
    @Column(length = 20, nullable = false)
    private CommentStatus status;

    @Column(length = 64)
    private String parentId;

    @Column(length = 80)
    private String replyToNickname;

    protected CommentRecordEntity() {
    }

    private CommentRecordEntity(CommentItem item) {
        this.id = item.id();
        update(item);
    }

    public static CommentRecordEntity from(CommentItem item) {
        return new CommentRecordEntity(item);
    }

    public void update(CommentItem item) {
        mediaId = item.mediaId();
        userId = item.userId();
        nickname = item.nickname();
        content = item.content();
        baseLikeCount = item.likeCount();
        createdAt = item.createdAt();
        status = item.status();
        parentId = item.parentId();
        replyToNickname = item.replyToNickname();
    }

    public CommentItem toModel() {
        return new CommentItem(
            id, mediaId, userId, nickname, content, baseLikeCount, createdAt, status, parentId, replyToNickname
        );
    }
}
