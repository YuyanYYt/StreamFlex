package com.streamflex.backend.model;

import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.Comparator;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.ConcurrentHashMap;

public class UserAccount {

    private final String id;
    private String nickname;
    private final String email;
    private final String passwordHash;
    private String avatarUrl;
    private String phone;
    private final Set<String> favorites = ConcurrentHashMap.newKeySet();
    private final Map<String, WatchHistoryItem> watchHistory = new ConcurrentHashMap<>();
    private volatile boolean vipActive;
    private volatile LocalDate vipExpireAt;
    private final boolean admin;
    private volatile boolean disabled;

    public UserAccount(
        String id,
        String nickname,
        String email,
        String passwordHash,
        String avatarUrl,
        String phone,
        boolean vipActive,
        LocalDate vipExpireAt,
        boolean admin,
        boolean disabled
    ) {
        this.id = id;
        this.nickname = nickname;
        this.email = email;
        this.passwordHash = passwordHash;
        this.avatarUrl = avatarUrl;
        this.phone = phone;
        this.vipActive = vipActive;
        this.vipExpireAt = vipExpireAt;
        this.admin = admin;
        this.disabled = disabled;
    }

    public String getId() {
        return id;
    }

    public String getNickname() {
        return nickname;
    }

    public String getEmail() {
        return email;
    }

    public String getPasswordHash() {
        return passwordHash;
    }

    public String getAvatarUrl() {
        return avatarUrl;
    }

    public String getPhone() {
        return phone;
    }

    public boolean isAdmin() {
        return admin;
    }

    public boolean isDisabled() {
        return disabled;
    }

    public void updateProfile(String nickname, String phone, String avatarUrl) {
        this.nickname = nickname;
        this.phone = phone;
        this.avatarUrl = avatarUrl;
    }

    public boolean isVipActive() {
        if (admin) {
            return true;
        }
        if (!vipActive || vipExpireAt == null) {
            return false;
        }
        return !vipExpireAt.isBefore(LocalDate.now(ZoneOffset.UTC));
    }

    public LocalDate getVipExpireAt() {
        return vipExpireAt;
    }

    public void activateVip() {
        this.vipActive = true;
        this.vipExpireAt = LocalDate.now(ZoneOffset.UTC).plusDays(365);
    }

    public void updateVipStatus(boolean active) {
        this.vipActive = active;
        this.vipExpireAt = active ? LocalDate.now(ZoneOffset.UTC).plusDays(365) : null;
    }

    public void updateDisabledStatus(boolean disabled) {
        this.disabled = disabled;
    }

    public boolean hasFavorite(String mediaId) {
        return favorites.contains(mediaId);
    }

    public void addFavorite(String mediaId) {
        favorites.add(mediaId);
    }

    public void removeFavorite(String mediaId) {
        favorites.remove(mediaId);
    }

    public void removeFavoriteIfPresent(String mediaId) {
        favorites.remove(mediaId);
    }

    public Set<String> getFavoritesSnapshot() {
        return Set.copyOf(favorites);
    }

    public void addFavorites(List<String> initialFavorites) {
        if (initialFavorites != null) {
            favorites.addAll(initialFavorites);
        }
    }

    public void addHistory(List<WatchHistoryItem> items) {
        if (items == null) {
            return;
        }
        items.forEach(item -> watchHistory.put(item.mediaId(), item));
    }

    public void updateHistory(String mediaId, double progressSeconds, double durationSeconds) {
        double normalizedDuration = durationSeconds > 0 ? durationSeconds : progressSeconds;
        double percent = normalizedDuration > 0
            ? Math.min(100.0, Math.max(0.0, progressSeconds / normalizedDuration * 100.0))
            : 0.0;
        watchHistory.put(
            mediaId,
            new WatchHistoryItem(mediaId, progressSeconds, normalizedDuration, percent, Instant.now())
        );
    }

    public void removeHistory(String mediaId) {
        watchHistory.remove(mediaId);
    }

    public void clearHistory() {
        watchHistory.clear();
    }

    public void purgeMediaReferences(String mediaId) {
        favorites.remove(mediaId);
        watchHistory.remove(mediaId);
    }

    public List<WatchHistoryItem> getHistorySnapshot() {
        return watchHistory.values()
            .stream()
            .sorted(Comparator.comparing(WatchHistoryItem::updatedAt).reversed())
            .toList();
    }

    public int getHistoryCount() {
        return watchHistory.size();
    }

    public String getPhoneMasked() {
        if (phone == null || phone.length() < 7) {
            return phone == null ? "" : phone;
        }
        return phone.substring(0, 3) + "****" + phone.substring(phone.length() - 4);
    }
}
