package com.streamflex.backend.repository;

import com.streamflex.backend.model.MediaRecordEntity;
import com.streamflex.backend.model.MediaStatus;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface MediaRecordRepository extends JpaRepository<MediaRecordEntity, String> {

    Optional<MediaRecordEntity> findByIdAndStatus(String id, MediaStatus status);

    List<MediaRecordEntity> findAllByIdInAndStatus(Collection<String> ids, MediaStatus status);

    boolean existsByVideoUrlAndIdNotAndVipOnlyAndStatus(String videoUrl, String id, boolean vipOnly, MediaStatus status);
}
