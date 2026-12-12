package com.streamflex.backend.repository;

import com.streamflex.backend.model.VideoIndexJobEntity;
import com.streamflex.backend.model.VideoIndexStatus;
import jakarta.persistence.LockModeType;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Lock;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface VideoIndexJobRepository extends JpaRepository<VideoIndexJobEntity, String> {

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    @Query("select j from VideoIndexJobEntity j where j.id = :id")
    Optional<VideoIndexJobEntity> findLockedById(@Param("id") String id);

    @Lock(LockModeType.PESSIMISTIC_WRITE)
    List<VideoIndexJobEntity> findByUploadUrlAndOwnsFileTrue(String uploadUrl);

    List<VideoIndexJobEntity> findByCleanupState(String cleanupState);

    boolean existsByUploadUrlAndIdNot(String uploadUrl, String id);

    List<VideoIndexJobEntity> findByStatusIn(Collection<VideoIndexStatus> statuses);

    List<VideoIndexJobEntity> findTop20ByOrderByCreatedAtDesc();

    Optional<VideoIndexJobEntity> findFirstByMediaIdOrderByCreatedAtDesc(String mediaId);
}
