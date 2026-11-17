package com.streamflex.backend.service;

import com.streamflex.backend.dto.MediaLikeResponse;
import com.streamflex.backend.model.MediaLikeEntity;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.repository.MediaLikeRepository;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.stereotype.Service;

/** Viewer engagement on a video: likes. */
@Service
public class EngagementService {

    private final MediaLikeRepository mediaLikeRepository;

    public EngagementService(MediaLikeRepository mediaLikeRepository) {
        this.mediaLikeRepository = mediaLikeRepository;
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
        mediaLikeRepository.deleteByMediaId(mediaId);
    }
}
