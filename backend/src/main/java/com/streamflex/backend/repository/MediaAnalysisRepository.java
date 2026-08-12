package com.streamflex.backend.repository;

import com.streamflex.backend.model.MediaAnalysisEntity;
import org.springframework.data.jpa.repository.JpaRepository;

public interface MediaAnalysisRepository extends JpaRepository<MediaAnalysisEntity, String> {
}
