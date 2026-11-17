package com.streamflex.backend.service;

import com.streamflex.backend.dto.DanmakuView;
import com.streamflex.backend.dto.MediaLikeResponse;
import com.streamflex.backend.model.DanmakuEntity;
import com.streamflex.backend.model.MediaLikeEntity;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.repository.DanmakuRepository;
import com.streamflex.backend.repository.MediaLikeRepository;
import java.time.Duration;
import java.time.Instant;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.regex.Pattern;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.web.server.ResponseStatusException;

/** Viewer engagement on a video: likes and time-synchronised bullet comments. */
@Service
public class EngagementService {

    private static final Pattern COLOR_PATTERN = Pattern.compile("^#[0-9a-fA-F]{6}$");
    private static final Set<String> ALLOWED_COLORS = Set.of(
        "#ffffff", "#fde047", "#fb7185", "#38bdf8", "#4ade80", "#c084fc", "#fb923c"
    );
    private static final String DEFAULT_COLOR = "#ffffff";
    private static final Duration SEND_INTERVAL = Duration.ofSeconds(3);

    private final DanmakuRepository danmakuRepository;
    private final MediaLikeRepository mediaLikeRepository;
    private final Map<String, Instant> lastDanmakuAtByUser = new ConcurrentHashMap<>();

    public EngagementService(
        DanmakuRepository danmakuRepository,
        MediaLikeRepository mediaLikeRepository
    ) {
        this.danmakuRepository = danmakuRepository;
        this.mediaLikeRepository = mediaLikeRepository;
    }

    public List<DanmakuView> listDanmaku(String mediaId, UserAccount viewer) {
        String viewerId = viewer == null ? null : viewer.getId();
        return danmakuRepository.findTop3000ByMediaIdOrderByTimeSecondsAsc(mediaId).stream()
            .map(item -> toView(item, viewerId))
            .toList();
    }

    public DanmakuView sendDanmaku(
        String mediaId,
        UserAccount user,
        String content,
        double timeSeconds,
        String color
    ) {
        Instant now = Instant.now();
        Instant previous = lastDanmakuAtByUser.get(user.getId());
        if (previous != null && Duration.between(previous, now).compareTo(SEND_INTERVAL) < 0) {
            throw new ResponseStatusException(HttpStatus.TOO_MANY_REQUESTS, "弹幕发送太快了，稍等几秒再试");
        }
        String normalized = content.replaceAll("\\s+", " ").trim();
        if (normalized.isEmpty()) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "弹幕内容不能为空");
        }
        DanmakuEntity saved = danmakuRepository.save(new DanmakuEntity(
            "dm-" + UUID.randomUUID().toString().replace("-", ""),
            mediaId,
            user.getId(),
            user.getNickname(),
            normalized,
            Math.max(0, timeSeconds),
            normalizeColor(color)
        ));
        lastDanmakuAtByUser.put(user.getId(), now);
        if (lastDanmakuAtByUser.size() > 20_000) {
            Instant threshold = now.minus(SEND_INTERVAL);
            lastDanmakuAtByUser.values().removeIf(sentAt -> sentAt.isBefore(threshold));
        }
        return toView(saved, user.getId());
    }

    public long countDanmaku(String mediaId) {
        return danmakuRepository.countByMediaId(mediaId);
    }

    public long countLikes(String mediaId) {
        return mediaLikeRepository.countByMediaId(mediaId);
    }

    public boolean isLikedBy(String mediaId, UserAccount user) {
        return user != null && mediaLikeRepository.existsById(MediaLikeEntity.idFor(mediaId, user.getId()));
    }

    public MediaLikeResponse setLike(String mediaId, UserAccount user, boolean liked) {
        String likeId = MediaLikeEntity.idFor(mediaId, user.getId());
        if (liked) {
            if (!mediaLikeRepository.existsById(likeId)) {
                try {
                    mediaLikeRepository.save(new MediaLikeEntity(mediaId, user.getId()));
                } catch (DataIntegrityViolationException ignored) {
                    // A concurrent request already stored the same like.
                }
            }
        } else if (mediaLikeRepository.existsById(likeId)) {
            mediaLikeRepository.deleteById(likeId);
        }
        return new MediaLikeResponse(mediaId, liked, countLikes(mediaId));
    }

    public void purgeMedia(String mediaId) {
        danmakuRepository.deleteByMediaId(mediaId);
        mediaLikeRepository.deleteByMediaId(mediaId);
    }

    private String normalizeColor(String color) {
        if (color == null || !COLOR_PATTERN.matcher(color.trim()).matches()) {
            return DEFAULT_COLOR;
        }
        String normalized = color.trim().toLowerCase();
        return ALLOWED_COLORS.contains(normalized) ? normalized : DEFAULT_COLOR;
    }

    private DanmakuView toView(DanmakuEntity item, String viewerId) {
        return new DanmakuView(
            item.getId(),
            item.getMediaId(),
            item.getNickname(),
            item.getContent(),
            item.getTimeSeconds(),
            item.getColor(),
            viewerId != null && viewerId.equals(item.getUserId()),
            DateTimeFormatter.ISO_INSTANT.format(item.getCreatedAt())
        );
    }
}
