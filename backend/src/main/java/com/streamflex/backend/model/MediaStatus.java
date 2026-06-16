package com.streamflex.backend.model;

import java.util.Locale;

public enum MediaStatus {
    DRAFT,
    PUBLISHED,
    HIDDEN;

    public boolean isPubliclyVisible() {
        return this == PUBLISHED;
    }

    public static MediaStatus from(String value, MediaStatus fallback) {
        if (value == null || value.isBlank()) {
            return fallback;
        }
        try {
            return MediaStatus.valueOf(value.trim().toUpperCase(Locale.ROOT));
        } catch (IllegalArgumentException exception) {
            return fallback;
        }
    }
}
