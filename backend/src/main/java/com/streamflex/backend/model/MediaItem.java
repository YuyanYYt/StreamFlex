package com.streamflex.backend.model;

import java.util.List;

public record MediaItem(
    String id,
    String type,
    String title,
    String subtitle,
    List<String> genres,
    int year,
    String region,
    double rating,
    String duration,
    String quality,
    boolean vipOnly,
    String posterUrl,
    String videoUrl,
    String description,
    List<String> tags,
    double rankScore,
    long viewCount,
    String publishedAt,
    String releaseDate,
    String badge,
    String creatorName,
    String creatorFollowers,
    MediaStatus status,
    String createdAt,
    String updatedAt
) {
}
