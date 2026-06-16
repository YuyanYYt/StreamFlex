package com.streamflex.backend.dto;

import java.util.List;

public record AdminMediaView(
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
    String badge,
    String publishedAt,
    String releaseDate,
    String creatorName,
    String creatorFollowers,
    String status,
    String createdAt,
    String updatedAt,
    long commentsCount,
    long favoritesCount
) {
}
