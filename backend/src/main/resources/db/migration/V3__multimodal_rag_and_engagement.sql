-- Hierarchical multimodal RAG chunks, asynchronous index jobs and viewer engagement.
ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS duration_seconds DOUBLE PRECISION DEFAULT 0 NOT NULL;
ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS pipeline_version VARCHAR(40) DEFAULT 'legacy-v1' NOT NULL;

ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS chunk_type VARCHAR(24) DEFAULT 'chapter' NOT NULL;
ALTER TABLE knowledge_chunks ADD COLUMN IF NOT EXISTS keywords_json TEXT;

CREATE INDEX IF NOT EXISTS idx_knowledge_documents_checksum ON knowledge_documents (checksum);

CREATE TABLE IF NOT EXISTS video_index_jobs (
    id VARCHAR(40) PRIMARY KEY,
    upload_url VARCHAR(1000) NOT NULL,
    media_id VARCHAR(64),
    source_filename VARCHAR(255) NOT NULL,
    stored_filename VARCHAR(255) NOT NULL,
    content_type VARCHAR(100),
    size_bytes BIGINT NOT NULL,
    checksum VARCHAR(128),
    status VARCHAR(20) NOT NULL,
    stage VARCHAR(24) NOT NULL,
    progress INTEGER NOT NULL,
    message VARCHAR(255),
    error_message VARCHAR(1000),
    knowledge_id VARCHAR(48),
    reused BOOLEAN DEFAULT FALSE NOT NULL,
    owns_file BOOLEAN DEFAULT TRUE NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_video_index_jobs_status ON video_index_jobs (status, updated_at);
CREATE INDEX IF NOT EXISTS idx_video_index_jobs_media ON video_index_jobs (media_id, created_at);

CREATE TABLE IF NOT EXISTS danmaku (
    id VARCHAR(40) PRIMARY KEY,
    media_id VARCHAR(64) NOT NULL,
    user_id VARCHAR(32) NOT NULL,
    nickname VARCHAR(80) NOT NULL,
    content VARCHAR(200) NOT NULL,
    time_seconds DOUBLE PRECISION NOT NULL,
    color VARCHAR(16) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_danmaku_media_time ON danmaku (media_id, time_seconds);

CREATE TABLE IF NOT EXISTS media_likes (
    id VARCHAR(180) PRIMARY KEY,
    media_id VARCHAR(64) NOT NULL,
    user_id VARCHAR(32) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT uk_media_like_media_user UNIQUE (media_id, user_id)
);

CREATE TABLE IF NOT EXISTS search_keywords (
    keyword VARCHAR(80) PRIMARY KEY,
    hits BIGINT NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL
);

ALTER TABLE comments ADD COLUMN IF NOT EXISTS parent_id VARCHAR(64);
ALTER TABLE comments ADD COLUMN IF NOT EXISTS reply_to_nickname VARCHAR(80);
