package com.streamflex.backend.repository;

import com.streamflex.backend.model.WatchHistoryItem;
import java.time.ZoneOffset;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Repository;

@Repository
public class WatchHistoryRepository {

    private static final String H2_UPSERT = """
        MERGE INTO watch_history
            (user_id, media_id, progress_seconds, duration_seconds, progress_percent, updated_at)
        KEY (user_id, media_id) VALUES (?, ?, ?, ?, ?, ?)
        """;

    private static final String POSTGRES_UPSERT = """
        INSERT INTO watch_history
            (user_id, media_id, progress_seconds, duration_seconds, progress_percent, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT (user_id, media_id) DO UPDATE SET
            progress_seconds = EXCLUDED.progress_seconds,
            duration_seconds = EXCLUDED.duration_seconds,
            progress_percent = EXCLUDED.progress_percent,
            updated_at = EXCLUDED.updated_at
        """;

    private final JdbcTemplate jdbc;

    public WatchHistoryRepository(JdbcTemplate jdbc) {
        this.jdbc = jdbc;
    }

    public void upsert(String userId, WatchHistoryItem item) {
        jdbc.update(connection -> {
            String database = connection.getMetaData().getDatabaseProductName();
            String sql = "H2".equals(database) ? H2_UPSERT : POSTGRES_UPSERT;
            var statement = connection.prepareStatement(sql);
            statement.setString(1, userId);
            statement.setString(2, item.mediaId());
            statement.setDouble(3, item.progressSeconds());
            statement.setDouble(4, item.durationSeconds());
            statement.setDouble(5, item.progressPercent());
            statement.setObject(6, item.updatedAt().atOffset(ZoneOffset.UTC));
            return statement;
        });
    }

    public void delete(String userId, String mediaId) {
        jdbc.update("DELETE FROM watch_history WHERE user_id = ? AND media_id = ?", userId, mediaId);
    }

    public void deleteForUser(String userId) {
        jdbc.update("DELETE FROM watch_history WHERE user_id = ?", userId);
    }

    public void deleteForMedia(String mediaId) {
        jdbc.update("DELETE FROM watch_history WHERE media_id = ?", mediaId);
    }
}
