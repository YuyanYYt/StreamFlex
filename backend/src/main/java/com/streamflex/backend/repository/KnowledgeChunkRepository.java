package com.streamflex.backend.repository;

import com.streamflex.backend.model.KnowledgeChunkEntity;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.transaction.annotation.Transactional;

public interface KnowledgeChunkRepository extends JpaRepository<KnowledgeChunkEntity, String> {

    List<KnowledgeChunkEntity> findByKnowledgeIdOrderBySequenceNumber(String knowledgeId);

    long countByKnowledgeId(String knowledgeId);

    @Transactional
    void deleteByKnowledgeId(String knowledgeId);
}
