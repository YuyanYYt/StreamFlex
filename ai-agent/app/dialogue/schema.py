ALL_EVIDENCE = "all"
FRAME_ONLY = "frames"

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY,value TEXT);
CREATE TABLE IF NOT EXISTS evidence(
  id TEXT PRIMARY KEY,kind TEXT NOT NULL,start_ms INTEGER NOT NULL,end_ms INTEGER NOT NULL,
  body TEXT NOT NULL,asset_path TEXT NOT NULL,vector BLOB,source TEXT NOT NULL,
  embedding_model TEXT, embedding_key TEXT, source_ref TEXT NOT NULL,
  CHECK(end_ms>start_ms),CHECK(vector IS NULL OR length(vector)=8192));
CREATE INDEX IF NOT EXISTS evidence_kind_time ON evidence(kind,start_ms,end_ms);
CREATE INDEX IF NOT EXISTS evidence_hash ON evidence(embedding_key);
CREATE TABLE IF NOT EXISTS constituents(parent_id TEXT,child_id TEXT,PRIMARY KEY(parent_id,child_id));
CREATE TABLE IF NOT EXISTS embed_claims(embedding_key TEXT PRIMARY KEY, process_id INTEGER NOT NULL, touched REAL NOT NULL);
CREATE TABLE IF NOT EXISTS audio_review_details(evidence_id TEXT PRIMARY KEY,clarity TEXT NOT NULL,uncertainty TEXT,model TEXT NOT NULL,request_id TEXT NOT NULL,payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS text_summaries(id TEXT PRIMARY KEY,model TEXT NOT NULL,request_id TEXT NOT NULL,body TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS event_observations(event_id TEXT PRIMARY KEY,mentions TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS embed_cache(embedding_key TEXT PRIMARY KEY,vector BLOB NOT NULL CHECK(length(vector)=8192));
"""


