package com.streamflex.backend.repository;

import com.streamflex.backend.model.MediaLikeEntity;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.transaction.annotation.Transactional;

public interface MediaLikeRepository extends JpaRepository<MediaLikeEntity, String> {

    long countByMediaId(String mediaId);

    @Transactional
    void deleteByMediaId(String mediaId);
}
