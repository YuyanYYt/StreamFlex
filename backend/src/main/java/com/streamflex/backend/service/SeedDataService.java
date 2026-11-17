package com.streamflex.backend.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import com.streamflex.backend.model.CommentItem;
import com.streamflex.backend.model.CommentStatus;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.MediaStatus;
import com.streamflex.backend.model.SeedUserAccount;
import jakarta.annotation.PostConstruct;
import java.io.InputStream;
import java.time.Instant;
import java.util.List;
import java.util.stream.Stream;
import org.springframework.core.io.ClassPathResource;
import org.springframework.stereotype.Service;
import org.springframework.util.StringUtils;

@Service
public class SeedDataService {

    private final ObjectMapper objectMapper;
    private List<MediaItem> mediaItems = List.of();
    private List<CommentItem> commentItems = List.of();
    private List<SeedUserAccount> userItems = List.of();

    public SeedDataService(ObjectMapper objectMapper) {
        this.objectMapper = objectMapper;
    }

    @PostConstruct
    void load() {
        List<MediaItem> baseMedia = readList("seed/media.json", new TypeReference<List<MediaItem>>() {});
        mediaItems = Stream.concat(baseMedia.stream(), CuratedMediaSeedFactory.createAdditionalMedia().stream())
            .map(this::normalizeMedia)
            .toList();
        commentItems = readList("seed/comments.json", new TypeReference<List<CommentItem>>() {})
            .stream()
            .map(this::normalizeComment)
            .toList();
        userItems = readList("seed/users.json", new TypeReference<List<SeedUserAccount>>() {});
    }

    public List<MediaItem> mediaItems() {
        return mediaItems;
    }

    public List<CommentItem> commentItems() {
        return commentItems;
    }

    public List<SeedUserAccount> userItems() {
        return userItems;
    }

    private MediaItem normalizeMedia(MediaItem mediaItem) {
        String createdAt = StringUtils.hasText(mediaItem.createdAt()) ? mediaItem.createdAt() : mediaItem.publishedAt();
        String updatedAt = StringUtils.hasText(mediaItem.updatedAt()) ? mediaItem.updatedAt() : createdAt;
        String publishedAt = StringUtils.hasText(mediaItem.publishedAt()) ? mediaItem.publishedAt() : Instant.now().toString();
        return new MediaItem(
            mediaItem.id(),
            mediaItem.type(),
            mediaItem.title(),
            mediaItem.subtitle(),
            mediaItem.genres(),
            mediaItem.year(),
            mediaItem.region(),
            mediaItem.rating(),
            mediaItem.duration(),
            mediaItem.quality(),
            mediaItem.vipOnly(),
            mediaItem.posterUrl(),
            mediaItem.videoUrl(),
            mediaItem.description(),
            mediaItem.tags(),
            mediaItem.rankScore(),
            mediaItem.viewCount(),
            publishedAt,
            mediaItem.releaseDate(),
            mediaItem.badge(),
            mediaItem.creatorName(),
            mediaItem.creatorFollowers(),
            mediaItem.status() == null ? MediaStatus.PUBLISHED : mediaItem.status(),
            createdAt,
            updatedAt
        );
    }

    private CommentItem normalizeComment(CommentItem commentItem) {
        return new CommentItem(
            commentItem.id(),
            commentItem.mediaId(),
            commentItem.userId(),
            commentItem.nickname(),
            commentItem.content(),
            commentItem.likeCount(),
            commentItem.createdAt(),
            commentItem.status() == null ? CommentStatus.VISIBLE : commentItem.status(),
            commentItem.parentId(),
            commentItem.replyToNickname()
        );
    }

    private <T> List<T> readList(String path, TypeReference<List<T>> typeReference) {
        try (InputStream inputStream = new ClassPathResource(path).getInputStream()) {
            return objectMapper.readValue(inputStream, typeReference);
        } catch (Exception exception) {
            throw new IllegalStateException("Unable to load seed file: " + path, exception);
        }
    }
}
