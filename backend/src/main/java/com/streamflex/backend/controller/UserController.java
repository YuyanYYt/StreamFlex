package com.streamflex.backend.controller;

import com.streamflex.backend.dto.ActionResponse;
import com.streamflex.backend.dto.HistoryUpdateRequest;
import com.streamflex.backend.dto.HistoryView;
import com.streamflex.backend.dto.MediaSummaryView;
import com.streamflex.backend.dto.ProfileOverview;
import com.streamflex.backend.dto.ProfileResponse;
import com.streamflex.backend.dto.ToggleFavoriteResponse;
import com.streamflex.backend.dto.UpdateProfileRequest;
import com.streamflex.backend.dto.UserView;
import com.streamflex.backend.model.UserAccount;
import com.streamflex.backend.model.WatchHistoryItem;
import com.streamflex.backend.security.AuthenticatedUser;
import com.streamflex.backend.service.ContentService;
import com.streamflex.backend.service.PaymentService;
import com.streamflex.backend.service.RealtimeEventService;
import com.streamflex.backend.service.UserService;
import com.streamflex.backend.service.ViewMapper;
import jakarta.validation.Valid;
import java.util.ArrayList;
import java.util.List;
import org.springframework.security.core.Authentication;
import org.springframework.web.bind.annotation.DeleteMapping;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api/users/me")
public class UserController {

    private final UserService userService;
    private final ContentService contentService;
    private final ViewMapper viewMapper;
    private final RealtimeEventService realtimeEventService;
    private final PaymentService paymentService;

    public UserController(
        UserService userService,
        ContentService contentService,
        ViewMapper viewMapper,
        RealtimeEventService realtimeEventService,
        PaymentService paymentService
    ) {
        this.userService = userService;
        this.contentService = contentService;
        this.viewMapper = viewMapper;
        this.realtimeEventService = realtimeEventService;
        this.paymentService = paymentService;
    }

    @GetMapping("/profile")
    public ProfileResponse getProfile(Authentication authentication) {
        UserAccount user = currentUser(authentication);
        List<HistoryView> history = buildHistory(user);
        List<MediaSummaryView> favorites = contentService.getMediaSummaries(user.getFavoritesSnapshot());
        return new ProfileResponse(
            viewMapper.toUserView(user),
            new ProfileOverview(favorites.size(), history.size(), contentService.countCommentsByUser(user.getId())),
            history.stream().limit(3).toList(),
            favorites
        );
    }

    @PutMapping("/profile")
    public UserView updateProfile(@Valid @RequestBody UpdateProfileRequest request, Authentication authentication) {
        UserAccount updatedUser = userService.updateProfile(currentUser(authentication).getId(), request);
        realtimeEventService.publishUserChanged("profile-updated", updatedUser.getId());
        return viewMapper.toUserView(updatedUser);
    }

    @GetMapping("/favorites")
    public List<MediaSummaryView> getFavorites(Authentication authentication) {
        return contentService.getMediaSummaries(currentUser(authentication).getFavoritesSnapshot());
    }

    @PostMapping("/favorites/{mediaId}")
    public ToggleFavoriteResponse addFavorite(@PathVariable String mediaId, Authentication authentication) {
        UserAccount user = currentUser(authentication);
        contentService.requirePublicMedia(mediaId);
        userService.addFavorite(user.getId(), mediaId);
        realtimeEventService.publishFavoritesChanged("added", user.getId(), mediaId);
        realtimeEventService.publishMediaMetricsChanged(mediaId);
        return new ToggleFavoriteResponse(true, mediaId);
    }

    @DeleteMapping("/favorites/{mediaId}")
    public ToggleFavoriteResponse removeFavorite(@PathVariable String mediaId, Authentication authentication) {
        UserAccount user = currentUser(authentication);
        userService.removeFavorite(user.getId(), mediaId);
        realtimeEventService.publishFavoritesChanged("removed", user.getId(), mediaId);
        realtimeEventService.publishMediaMetricsChanged(mediaId);
        return new ToggleFavoriteResponse(false, mediaId);
    }

    @GetMapping("/history")
    public List<HistoryView> getHistory(Authentication authentication) {
        return buildHistory(currentUser(authentication));
    }

    @PostMapping("/history")
    public ActionResponse updateHistory(@Valid @RequestBody HistoryUpdateRequest request, Authentication authentication) {
        String userId = currentUserId(authentication);
        contentService.requirePublicMedia(request.mediaId());
        userService.updateHistory(userId, request.mediaId(), request.progressSeconds(), request.durationSeconds());
        realtimeEventService.publishHistoryChanged("saved", userId, request.mediaId());
        return new ActionResponse("观看进度已保存");
    }

    @DeleteMapping("/history/{mediaId}")
    public ActionResponse removeHistory(@PathVariable String mediaId, Authentication authentication) {
        String userId = currentUserId(authentication);
        userService.removeHistory(userId, mediaId);
        realtimeEventService.publishHistoryChanged("removed", userId, mediaId);
        return new ActionResponse("观看记录已删除");
    }

    @DeleteMapping("/history")
    public ActionResponse clearHistory(Authentication authentication) {
        String userId = currentUserId(authentication);
        userService.clearHistory(userId);
        realtimeEventService.publishHistoryChanged("cleared", userId, null);
        return new ActionResponse("观看记录已清空");
    }

    @PostMapping("/vip/activate")
    public UserView activateVip(Authentication authentication) {
        UserAccount updatedUser = paymentService.purchaseDefaultPlanForLocalUi(currentUser(authentication).getId());
        realtimeEventService.publishUserChanged("vip-activated", updatedUser.getId());
        return viewMapper.toUserView(updatedUser);
    }

    private UserAccount currentUser(Authentication authentication) {
        return userService.requireUser(currentUserId(authentication));
    }

    private String currentUserId(Authentication authentication) {
        return ((AuthenticatedUser) authentication.getPrincipal()).userId();
    }

    private List<HistoryView> buildHistory(UserAccount user) {
        List<HistoryView> historyViews = new ArrayList<>();
        for (WatchHistoryItem historyItem : user.getHistorySnapshot()) {
            contentService.findPublicMedia(historyItem.mediaId()).ifPresent(mediaItem ->
                historyViews.add(viewMapper.toHistoryView(historyItem, mediaItem, contentService.resolveViewCount(mediaItem.id())))
            );
        }
        return historyViews;
    }
}
