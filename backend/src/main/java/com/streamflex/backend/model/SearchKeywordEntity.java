package com.streamflex.backend.model;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.Id;
import jakarta.persistence.Table;
import java.time.Instant;

/** Legacy search statistics retained for compatibility with existing databases. */
@Entity
@Table(name = "search_keywords")
public class SearchKeywordEntity {

    @Id
    @Column(length = 80)
    private String keyword;

    @Column(nullable = false)
    private long hits;

    @Column(nullable = false)
    private Instant updatedAt;

    protected SearchKeywordEntity() {
    }

    public SearchKeywordEntity(String keyword) {
        this.keyword = keyword;
        this.hits = 0;
        this.updatedAt = Instant.now();
    }

    public void hit() {
        hits += 1;
        updatedAt = Instant.now();
    }

    public String getKeyword() {
        return keyword;
    }

    public long getHits() {
        return hits;
    }
}
