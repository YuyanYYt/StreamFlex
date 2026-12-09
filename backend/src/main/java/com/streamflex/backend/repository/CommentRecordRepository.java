package com.streamflex.backend.repository;

import com.streamflex.backend.model.CommentRecordEntity;
import java.util.List;
import java.util.Optional;
import org.springframework.data.repository.query.Param;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.jpa.repository.JpaRepository;

public interface CommentRecordRepository extends JpaRepository<CommentRecordEntity, String> {
    List<CommentRecordEntity> findAllByMediaId(String mediaId);
    long countByMediaId(String mediaId);
    int countByUserId(String userId);
    void deleteByMediaId(String mediaId);

    @Query("select c.mediaId from CommentRecordEntity c where c.id = :id")
    Optional<String> findMediaId(@Param("id") String id);

    @Query("select c.id from CommentRecordEntity c where c.parentId = :parent")
    List<String> findReplyIds(@Param("parent") String parent);
}
