-- The danmaku (bullet comment) feature was removed; drop its table.
DROP INDEX IF EXISTS idx_danmaku_media_time;
DROP TABLE IF EXISTS danmaku;
