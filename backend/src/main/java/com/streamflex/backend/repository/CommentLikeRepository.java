package com.streamflex.backend.repository;

import com.streamflex.backend.model.CommentLikeEntity;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.transaction.annotation.Transactional;

public interface CommentLikeRepository extends JpaRepository<CommentLikeEntity, String> {

    @Transactional
    void deleteByCommentIdAndUserId(String commentId, String userId);

    @Transactional
    void deleteByCommentId(String commentId);
}
