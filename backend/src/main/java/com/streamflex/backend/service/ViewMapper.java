package com.streamflex.backend.service;

import com.streamflex.backend.dto.CommentResponse;
import com.streamflex.backend.dto.HistoryView;
import com.streamflex.backend.dto.MediaSummaryView;
import com.streamflex.backend.dto.UserView;
import com.streamflex.backend.model.CommentItem;
import com.streamflex.backend.model.MediaItem;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.model.WatchHistoryItem;
import java.time.format.DateTimeFormatter;
import org.springframework.stereotype.Component;

@Component
public class ViewMapper {

    public MediaSummaryView toMediaSummary(MediaItem mediaItem) {
        return toMediaSummary(mediaItem, mediaItem.viewCount());
    }

    public MediaSummaryView toMediaSummary(MediaItem mediaItem, long effectiveViewCount) {
        return new MediaSummaryView(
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
            effectiveViewCount,
            mediaItem.badge()
        );
    }

    public CommentResponse toCommentResponse(
        CommentItem commentItem,
        int likeCount,
        boolean ownedByCurrentUser,
        boolean likedByMe
    ) {
        return new CommentResponse(
            commentItem.id(),
            commentItem.mediaId(),
            commentItem.userId(),
            commentItem.nickname(),
            commentItem.content(),
            likeCount,
            ownedByCurrentUser,
            likedByMe,
            DateTimeFormatter.ISO_INSTANT.format(commentItem.createdAt()),
            commentItem.parentId(),
            commentItem.replyToNickname()
        );
    }

    public UserView toUserView(UserAccount userAccount) {
        String vipExpireAt = userAccount.getVipExpireAt() == null
            ? null
            : DateTimeFormatter.ISO_LOCAL_DATE.format(userAccount.getVipExpireAt());
        return new UserView(
            userAccount.getId(),
            userAccount.getNickname(),
            userAccount.getEmail(),
            userAccount.getAvatarUrl(),
            userAccount.getPhone(),
            userAccount.getPhoneMasked(),
            userAccount.isVipActive(),
            vipExpireAt,
            userAccount.isAdmin()
        );
    }

    public HistoryView toHistoryView(WatchHistoryItem historyItem, MediaItem mediaItem, long effectiveViewCount) {
        return new HistoryView(
            historyItem.mediaId(),
            historyItem.progressSeconds(),
            historyItem.durationSeconds(),
            Math.round(historyItem.progressPercent() * 10.0) / 10.0,
            DateTimeFormatter.ISO_INSTANT.format(historyItem.updatedAt()),
            toMediaSummary(mediaItem, effectiveViewCount)
        );
    }

    public HistoryView toHistoryView(WatchHistoryItem historyItem, MediaItem mediaItem) {
        return toHistoryView(historyItem, mediaItem, mediaItem.viewCount());
    }
}
