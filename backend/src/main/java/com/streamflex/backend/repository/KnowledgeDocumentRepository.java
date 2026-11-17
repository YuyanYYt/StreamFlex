package com.streamflex.backend.repository;

import com.streamflex.backend.model.KnowledgeDocumentEntity;
import java.util.List;
import java.util.Optional;
import java.util.Collection;
import org.springframework.data.jpa.repository.JpaRepository;

public interface KnowledgeDocumentRepository extends JpaRepository<KnowledgeDocumentEntity, String> {

    Optional<KnowledgeDocumentEntity> findByUploadUrl(String uploadUrl);

    Optional<KnowledgeDocumentEntity> findByMediaId(String mediaId);

    List<KnowledgeDocumentEntity> findAllByMediaId(String mediaId);

    List<KnowledgeDocumentEntity> findByMediaIdIn(Collection<String> mediaIds);

    List<KnowledgeDocumentEntity> findByChecksumAndPipelineVersionOrderByCreatedAtDesc(
        String checksum,
        String pipelineVersion
    );
}
