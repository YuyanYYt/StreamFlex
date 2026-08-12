package com.streamflex.backend.repository;

import com.streamflex.backend.model.CommentRecordEntity;
import org.springframework.data.jpa.repository.JpaRepository;

public interface CommentRecordRepository extends JpaRepository<CommentRecordEntity, String> {
}
