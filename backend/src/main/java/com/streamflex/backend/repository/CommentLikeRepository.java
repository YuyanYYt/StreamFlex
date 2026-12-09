package com.streamflex.backend.repository;

import org.springframework.data.repository.query.Param;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.jpa.repository.Modifying;
import java.util.Collection;
import java.util.List;
import com.streamflex.backend.model.CommentLikeEntity;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.transaction.annotation.Transactional;

public interface CommentLikeRepository extends JpaRepository<CommentLikeEntity, String> {

    @Transactional
    void deleteByCommentIdAndUserId(String commentId, String userId);

    List<CommentLikeEntity> findByCommentIdIn(Collection<String> ids);
    void deleteByCommentIdIn(Collection<String> ids);

    @Modifying
    @Query("""
        delete from CommentLikeEntity l where l.commentId in
        (select c.id from CommentRecordEntity c where c.mediaId = :mediaId)
        """)
    void deleteForMedia(@Param("mediaId") String mediaId);
}
