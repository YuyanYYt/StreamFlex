-- Existing bindings remain on the legacy read path until a verified rebuild.
ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS evidence_version VARCHAR(64);
ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS source_generation BIGINT;
ALTER TABLE media_items ADD COLUMN IF NOT EXISTS source_generation BIGINT DEFAULT 0 NOT NULL;
ALTER TABLE media_items ADD COLUMN IF NOT EXISTS active_index_job_id VARCHAR(40);
ALTER TABLE video_index_jobs ADD COLUMN IF NOT EXISTS source_generation BIGINT DEFAULT 0 NOT NULL;
ALTER TABLE video_index_jobs ADD COLUMN IF NOT EXISTS attempt INTEGER DEFAULT 1 NOT NULL;
ALTER TABLE video_index_jobs ADD COLUMN IF NOT EXISTS deadline_at TIMESTAMP WITH TIME ZONE;
ALTER TABLE video_index_jobs ADD COLUMN IF NOT EXISTS story_job_id VARCHAR(128);
ALTER TABLE video_index_jobs ADD COLUMN IF NOT EXISTS catalog_job_id VARCHAR(128);
ALTER TABLE video_index_jobs ADD COLUMN IF NOT EXISTS remote_phase VARCHAR(16);
ALTER TABLE video_index_jobs ADD COLUMN IF NOT EXISTS cleanup_state VARCHAR(16);
ALTER TABLE video_index_jobs ADD COLUMN IF NOT EXISTS recovery_attempts INTEGER DEFAULT 0 NOT NULL;
CREATE INDEX IF NOT EXISTS idx_video_jobs_cleanup ON video_index_jobs(cleanup_state);
