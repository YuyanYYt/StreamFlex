package com.streamflex.backend.repository;

import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.Lock;
import com.streamflex.backend.model.KnowledgeDocumentEntity;
import com.streamflex.backend.model.MediaStatus;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface KnowledgeDocumentRepository extends JpaRepository<KnowledgeDocumentEntity, String> {

    Optional<KnowledgeDocumentEntity> findByUploadUrl(String uploadUrl);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select d from KnowledgeDocumentEntity d where d.uploadUrl = :url")
    Optional<KnowledgeDocumentEntity> findLockedByUploadUrl(@Param("url") String url);

    Optional<KnowledgeDocumentEntity> findByMediaId(String mediaId);

    List<KnowledgeDocumentEntity> findAllByMediaId(String mediaId);

    List<KnowledgeDocumentEntity> findByMediaIdIn(Collection<String> mediaIds);

    @Query("""
        select d.id as knowledgeId, m.id as mediaId, m.title as mediaTitle
        from KnowledgeDocumentEntity d, MediaRecordEntity m
        where d.mediaId = m.id and m.status = :status and m.id = coalesce(:mediaId, m.id)
          and (:includeVip = true or (m.vipOnly = false and not exists (
              select alias.id from MediaRecordEntity alias
              where m.videoUrl like '/uploads/videos/%' and alias.videoUrl = m.videoUrl
                and alias.vipOnly = true and alias.status = :status)))
        """)
    List<KnowledgeBinding> findBindingsByMediaStatus(
        @Param("status") MediaStatus status,
        @Param("mediaId") String mediaId,
        @Param("includeVip") boolean includeVip
    );

    List<KnowledgeDocumentEntity> findByChecksumAndPipelineVersionOrderByCreatedAtDesc(
        String checksum,
        String pipelineVersion
    );

    interface KnowledgeBinding {
        String getKnowledgeId();

        String getMediaId();

        String getMediaTitle();
    }
}
