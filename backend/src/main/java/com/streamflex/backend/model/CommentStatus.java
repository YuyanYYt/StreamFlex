package com.streamflex.backend.model;

import java.util.Locale;

public enum CommentStatus {
    VISIBLE,
    HIDDEN;

    public boolean isVisible() {
        return this == VISIBLE;
    }

    public static CommentStatus from(String value, CommentStatus fallback) {
        if (value == null || value.isBlank()) {
            return fallback;
        }
        try {
            return CommentStatus.valueOf(value.trim().toUpperCase(Locale.ROOT));
        } catch (IllegalArgumentException exception) {
            return fallback;
        }
    }
}
