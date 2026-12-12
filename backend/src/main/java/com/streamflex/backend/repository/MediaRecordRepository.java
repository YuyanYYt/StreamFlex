package com.streamflex.backend.repository;

import org.springframework.data.repository.query.Param;
import org.springframework.data.jpa.repository.Query;
import jakarta.persistence.LockModeType;
import org.springframework.data.jpa.repository.Lock;
import com.streamflex.backend.model.MediaRecordEntity;
import com.streamflex.backend.model.MediaStatus;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface MediaRecordRepository extends JpaRepository<MediaRecordEntity, String> {

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select m from MediaRecordEntity m where m.id = :id")
    Optional<MediaRecordEntity> findLockedById(@Param("id") String id);

    Optional<MediaRecordEntity> findByIdAndStatus(String id, MediaStatus status);

    boolean existsByVideoUrl(String videoUrl);

    List<MediaRecordEntity> findAllByIdInAndStatus(Collection<String> ids, MediaStatus status);

    boolean existsByVideoUrlAndIdNotAndVipOnlyAndStatus(String videoUrl, String id, boolean vipOnly, MediaStatus status);
}
