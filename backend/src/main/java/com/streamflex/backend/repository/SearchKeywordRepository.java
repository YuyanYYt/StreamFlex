package com.streamflex.backend.repository;

import com.streamflex.backend.model.SearchKeywordEntity;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;

public interface SearchKeywordRepository extends JpaRepository<SearchKeywordEntity, String> {

    List<SearchKeywordEntity> findTop10ByOrderByHitsDescUpdatedAtDesc();
}
