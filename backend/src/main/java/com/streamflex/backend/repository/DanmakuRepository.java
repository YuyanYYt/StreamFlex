package com.streamflex.backend.repository;

import com.streamflex.backend.model.DanmakuEntity;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.transaction.annotation.Transactional;

public interface DanmakuRepository extends JpaRepository<DanmakuEntity, String> {

    List<DanmakuEntity> findTop3000ByMediaIdOrderByTimeSecondsAsc(String mediaId);

    long countByMediaId(String mediaId);

    @Transactional
    void deleteByMediaId(String mediaId);
}
