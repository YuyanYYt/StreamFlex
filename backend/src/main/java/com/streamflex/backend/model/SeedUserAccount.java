package com.streamflex.backend.model;

import java.time.LocalDate;
import java.util.List;

public record SeedUserAccount(
    String id,
    String nickname,
    String email,
    String password,
    String avatarUrl,
    String phone,
    boolean vipActive,
    LocalDate vipExpireAt,
    boolean disabled,
    List<String> favorites,
    List<WatchHistoryItem> watchHistory
) {
}
