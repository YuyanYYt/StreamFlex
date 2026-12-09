package com.streamflex.backend;

import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.Statement;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** A database that already holds V2 data must upgrade in place without losing rows. */
class MigrationUpgradeTests {

    private static final String URL =
        "jdbc:h2:mem:streamflex-upgrade;MODE=PostgreSQL;DB_CLOSE_DELAY=-1;DATABASE_TO_LOWER=TRUE";

    @Test
    void existingKnowledgeAndCommentsSurviveTheV3Upgrade() throws Exception {
        migrate("2");
        try (Connection connection = DriverManager.getConnection(URL, "sa", "");
             Statement statement = connection.createStatement()) {
            statement.executeUpdate("""
                INSERT INTO knowledge_documents (
                    id, upload_url, media_id, checksum, source_filename, title, summary, plot, metadata_json,
                    analysis_model, embedding_model, embedding_dimensions, created_at, updated_at
                ) VALUES (
                    'kb-old', '/uploads/videos/old.mp4', 'movie-1', 'abc', 'old.mp4', 'Old', 'summary', 'plot', '{}',
                    'model', 'local-char-ngram-512d-v1', 512, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP
                )
                """);
            statement.executeUpdate("""
                INSERT INTO knowledge_chunks (
                    id, knowledge_id, media_id, sequence_number, start_seconds, end_seconds, title, content,
                    embedding_json, embedding_model, embedding_dimensions
                ) VALUES (
                    'chunk-old', 'kb-old', 'movie-1', 0, 0, 60, '开场', '开场：旧数据', '[0.1]',
                    'local-char-ngram-512d-v1', 512
                )
                """);
            statement.executeUpdate("""
                INSERT INTO knowledge_documents (
                    id, upload_url, media_id, checksum, source_filename, title, summary, plot, metadata_json,
                    analysis_model, embedding_model, embedding_dimensions, created_at, updated_at
                ) SELECT 'kb-older', '/uploads/videos/older.mp4', media_id, checksum, source_filename, title,
                    summary, plot, metadata_json, analysis_model, embedding_model, embedding_dimensions,
                    created_at, TIMESTAMP '2000-01-01 00:00:00' FROM knowledge_documents WHERE id='kb-old'
                """);
            statement.executeUpdate("""
                INSERT INTO knowledge_chunks (
                    id, knowledge_id, media_id, sequence_number, start_seconds, end_seconds, title, content,
                    embedding_json, embedding_model, embedding_dimensions
                ) SELECT 'chunk-older', 'kb-older', media_id, sequence_number, start_seconds, end_seconds,
                    title, content, embedding_json, embedding_model, embedding_dimensions
                    FROM knowledge_chunks WHERE id='chunk-old'
                """);
            statement.executeUpdate("""
                INSERT INTO comments (id, media_id, user_id, nickname, content, base_like_count, created_at, status)
                VALUES ('comment-old', 'movie-1', 'user-1', '老用户', '旧评论', 3, CURRENT_TIMESTAMP, 'VISIBLE')
                """);
        }

        migrate(null);

        try (Connection connection = DriverManager.getConnection(URL, "sa", "");
             Statement statement = connection.createStatement()) {
            try (ResultSet row = statement.executeQuery(
                "SELECT chunk_type, keywords_json, content FROM knowledge_chunks WHERE id = 'chunk-old'")) {
                assertTrue(row.next());
                assertEquals("chapter", row.getString("chunk_type"));
                assertNull(row.getString("keywords_json"));
                assertEquals("开场：旧数据", row.getString("content"));
            }
            try (ResultSet row = statement.executeQuery(
                "SELECT pipeline_version, duration_seconds FROM knowledge_documents WHERE id = 'kb-old'")) {
                assertTrue(row.next());
                assertEquals("legacy-v1", row.getString("pipeline_version"));
                assertEquals(0.0, row.getDouble("duration_seconds"));
            }
            try (ResultSet row = statement.executeQuery(
                "SELECT parent_id, content FROM comments WHERE id = 'comment-old'")) {
                assertTrue(row.next());
                assertNull(row.getString("parent_id"));
                assertEquals("旧评论", row.getString("content"));
            }
            try (ResultSet row = statement.executeQuery(
                "SELECT d.media_id, c.media_id, c.content FROM knowledge_documents d "
                  + "JOIN knowledge_chunks c ON c.knowledge_id=d.id WHERE d.id='kb-older'")) {
                assertTrue(row.next());
                assertNull(row.getString(1));
                assertNull(row.getString(2));
                assertEquals("开场：旧数据", row.getString(3));
            }
            try (ResultSet row = statement.executeQuery("SELECT id FROM knowledge_documents WHERE media_id='movie-1'")) {
                assertTrue(row.next());
                assertEquals("kb-old", row.getString(1));
            }
            try (ResultSet row = statement.executeQuery("SELECT COUNT(*) FROM video_index_jobs")) {
                assertTrue(row.next());
                assertEquals(0, row.getInt(1));
            }
        }
    }

    private void migrate(String target) {
        var configuration = Flyway.configure()
            .dataSource(URL, "sa", "")
            .locations("classpath:db/migration");
        if (target != null) {
            configuration.target(target);
        }
        configuration.load().migrate();
    }
}
