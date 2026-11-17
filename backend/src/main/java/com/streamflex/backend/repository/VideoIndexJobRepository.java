package com.streamflex.backend.repository;

import com.streamflex.backend.model.VideoIndexJobEntity;
import com.streamflex.backend.model.VideoIndexStatus;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface VideoIndexJobRepository extends JpaRepository<VideoIndexJobEntity, String> {

    List<VideoIndexJobEntity> findByStatusIn(Collection<VideoIndexStatus> statuses);

    List<VideoIndexJobEntity> findTop20ByOrderByCreatedAtDesc();

    Optional<VideoIndexJobEntity> findFirstByMediaIdOrderByCreatedAtDesc(String mediaId);
}
