package com.streamflex.backend.model;

import jakarta.persistence.CollectionTable;
import jakarta.persistence.Column;
import jakarta.persistence.ElementCollection;
import jakarta.persistence.Entity;
import jakarta.persistence.FetchType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.Table;
import jakarta.persistence.UniqueConstraint;
import jakarta.persistence.Version;
import java.time.Instant;
import java.time.LocalDate;
import java.time.ZoneOffset;
import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

@Entity
@Table(
    name = "users",
    uniqueConstraints = @UniqueConstraint(name = "uk_users_email", columnNames = "email")
)
public class UserAccount {

    @Id
    @Column(length = 32, nullable = false, updatable = false)
    private String id;

    @Column(length = 80, nullable = false)
    private String nickname;

    @Column(length = 190, nullable = false, updatable = false)
    private String email;

    @Column(length = 100, nullable = false)
    private String passwordHash;

    @Column(columnDefinition = "TEXT")
    private String avatarUrl;

    @Column(length = 32)
    private String phone;

    @ElementCollection(fetch = FetchType.EAGER)
    @CollectionTable(
        name = "user_favorites",
        joinColumns = @JoinColumn(name = "user_id"),
        uniqueConstraints = @UniqueConstraint(
            name = "uk_user_favorites_user_media",
            columnNames = {"user_id", "media_id"}
        )
    )
    @Column(name = "media_id", length = 64, nullable = false)
    private Set<String> favorites = new HashSet<>();

    @ElementCollection(fetch = FetchType.EAGER)
    @CollectionTable(
        name = "watch_history",
        joinColumns = @JoinColumn(name = "user_id"),
        uniqueConstraints = @UniqueConstraint(
            name = "uk_watch_history_user_media",
            columnNames = {"user_id", "media_id"}
        )
    )
    private List<WatchHistoryItem> watchHistory = new ArrayList<>();

    @Column(nullable = false)
    private boolean vipActive;

    private LocalDate vipExpireAt;

    @Column(nullable = false, updatable = false)
    private boolean admin;

    @Column(nullable = false)
    private boolean disabled;

    @Version
    private long version;

    protected UserAccount() {
    }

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
        activateVip(365);
    }

    public void activateVip(int durationDays) {
        LocalDate today = LocalDate.now(ZoneOffset.UTC);
        LocalDate baseDate = isVipActive() && vipExpireAt != null ? vipExpireAt : today;
        this.vipActive = true;
        this.vipExpireAt = baseDate.plusDays(Math.max(1, durationDays));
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
        items.forEach(item -> {
            watchHistory.removeIf(existing -> existing.mediaId().equals(item.mediaId()));
            watchHistory.add(item);
        });
    }

    public void updateHistory(String mediaId, double progressSeconds, double durationSeconds) {
        double normalizedDuration = durationSeconds > 0 ? durationSeconds : progressSeconds;
        double percent = normalizedDuration > 0
            ? Math.min(100.0, Math.max(0.0, progressSeconds / normalizedDuration * 100.0))
            : 0.0;
        watchHistory.removeIf(item -> item.mediaId().equals(mediaId));
        watchHistory.add(new WatchHistoryItem(mediaId, progressSeconds, normalizedDuration, percent, Instant.now()));
    }

    public void removeHistory(String mediaId) {
        watchHistory.removeIf(item -> item.mediaId().equals(mediaId));
    }

    public void clearHistory() {
        watchHistory.clear();
    }

    public void purgeMediaReferences(String mediaId) {
        favorites.remove(mediaId);
        removeHistory(mediaId);
    }

    public List<WatchHistoryItem> getHistorySnapshot() {
        return watchHistory.stream()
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
