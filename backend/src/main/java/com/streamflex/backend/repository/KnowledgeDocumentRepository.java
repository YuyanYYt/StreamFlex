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

    String CURRENT_VERSION = """
        ((d.evidenceVersion is null and d.sourceGeneration is null)
          or (d.evidenceVersion is not null and d.sourceGeneration = m.sourceGeneration))
        """;

    @Query("""
        select d from KnowledgeDocumentEntity d left join MediaRecordEntity m on d.mediaId = m.id
        where d.mediaId = :mediaId and
        """ + CURRENT_VERSION)
    Optional<KnowledgeDocumentEntity> findByMediaId(@Param("mediaId") String mediaId);

    @Query("""
        select d.id as knowledgeId, d.checksum as sourceSha256, d.evidenceVersion as evidenceVersion,
               d.sourceGeneration as sourceGeneration, m.sourceGeneration as mediaGeneration,
               m.activeIndexJobId as activeIndexJobId
        from MediaRecordEntity m left join KnowledgeDocumentEntity d on d.mediaId = m.id
        where m.id = :mediaId
        """)
    Optional<PublicationBinding> findPublicationByMediaId(@Param("mediaId") String mediaId);

    interface PublicationBinding {
        String getKnowledgeId();
        String getSourceSha256();
        String getEvidenceVersion();
        Long getSourceGeneration();
        Long getMediaGeneration();
        String getActiveIndexJobId();
    }

    List<KnowledgeDocumentEntity> findAllByMediaId(String mediaId);

    @Query("""
        select d from KnowledgeDocumentEntity d left join MediaRecordEntity m on d.mediaId = m.id
        where d.mediaId in :mediaIds and
        """ + CURRENT_VERSION)
    List<KnowledgeDocumentEntity> findByMediaIdIn(@Param("mediaIds") Collection<String> mediaIds);

    String VISIBLE_BINDINGS = """
        select d.id as knowledgeId, m.id as mediaId, m.title as mediaTitle
        from KnowledgeDocumentEntity d, MediaRecordEntity m
        where d.mediaId = m.id and m.status = :status and m.id = coalesce(:mediaId, m.id)
          and (:includeVip = true or (m.vipOnly = false and not exists (
              select alias.id from MediaRecordEntity alias
              where m.videoUrl like '/uploads/videos/%' and alias.videoUrl = m.videoUrl
                and alias.vipOnly = true and alias.status = :status)))
          and
        """ + CURRENT_VERSION;

    @Query(VISIBLE_BINDINGS)
    List<KnowledgeBinding> findBindingsByMediaStatus(
        @Param("status") MediaStatus status,
        @Param("mediaId") String mediaId,
        @Param("includeVip") boolean includeVip
    );

    @Query(VISIBLE_BINDINGS + " and d.id in :knowledgeIds")
    List<KnowledgeBinding> findVisibleMatches(
        @Param("status") MediaStatus status,
        @Param("mediaId") String mediaId,
        @Param("includeVip") boolean includeVip,
        @Param("knowledgeIds") Collection<String> knowledgeIds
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
