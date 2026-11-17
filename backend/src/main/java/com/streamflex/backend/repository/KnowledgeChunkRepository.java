package com.streamflex.backend.repository;

import com.streamflex.backend.model.KnowledgeChunkEntity;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;
import org.springframework.transaction.annotation.Transactional;

public interface KnowledgeChunkRepository extends JpaRepository<KnowledgeChunkEntity, String> {

    List<KnowledgeChunkEntity> findByKnowledgeIdOrderBySequenceNumber(String knowledgeId);

    long countByKnowledgeId(String knowledgeId);

    @Query("select c.chunkType, count(c) from KnowledgeChunkEntity c where c.knowledgeId = :knowledgeId group by c.chunkType")
    List<Object[]> countByChunkType(@Param("knowledgeId") String knowledgeId);

    @Transactional
    void deleteByKnowledgeId(String knowledgeId);
}
