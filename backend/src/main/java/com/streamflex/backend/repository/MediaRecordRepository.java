package com.streamflex.backend.repository;

import com.streamflex.backend.model.MediaRecordEntity;
import org.springframework.data.jpa.repository.JpaRepository;

public interface MediaRecordRepository extends JpaRepository<MediaRecordEntity, String> {
}
