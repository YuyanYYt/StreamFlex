package com.streamflex.backend.repository;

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

    Optional<KnowledgeDocumentEntity> findByMediaId(String mediaId);

    List<KnowledgeDocumentEntity> findAllByMediaId(String mediaId);

    List<KnowledgeDocumentEntity> findByMediaIdIn(Collection<String> mediaIds);

    @Query("""
        select d.id as knowledgeId, m.id as mediaId, m.title as mediaTitle
        from KnowledgeDocumentEntity d, MediaRecordEntity m
        where d.mediaId = m.id and m.status = :status and m.id = coalesce(:mediaId, m.id)
        """)
    List<KnowledgeBinding> findBindingsByMediaStatus(
        @Param("status") MediaStatus status,
        @Param("mediaId") String mediaId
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
