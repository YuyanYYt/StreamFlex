CREATE TABLE IF NOT EXISTS knowledge_documents (
    id VARCHAR(48) PRIMARY KEY,
    upload_url VARCHAR(1000) NOT NULL,
    media_id VARCHAR(64),
    checksum VARCHAR(128) NOT NULL,
    source_filename VARCHAR(255) NOT NULL,
    title VARCHAR(255) NOT NULL,
    summary TEXT NOT NULL,
    plot TEXT NOT NULL,
    metadata_json TEXT,
    analysis_model VARCHAR(100) NOT NULL,
    embedding_model VARCHAR(100) NOT NULL,
    embedding_dimensions INTEGER NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE NOT NULL,
    updated_at TIMESTAMP WITH TIME ZONE NOT NULL,
    CONSTRAINT uk_knowledge_document_upload_url UNIQUE (upload_url)
);

CREATE TABLE IF NOT EXISTS knowledge_chunks (
    id VARCHAR(56) PRIMARY KEY,
    knowledge_id VARCHAR(48) NOT NULL,
    media_id VARCHAR(64),
    sequence_number INTEGER NOT NULL,
    start_seconds DOUBLE PRECISION NOT NULL,
    end_seconds DOUBLE PRECISION NOT NULL,
    title VARCHAR(255) NOT NULL,
    content TEXT NOT NULL,
    embedding_json TEXT NOT NULL,
    embedding_model VARCHAR(100) NOT NULL,
    embedding_dimensions INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_knowledge_documents_media ON knowledge_documents (media_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_document_sequence ON knowledge_chunks (knowledge_id, sequence_number);
CREATE INDEX IF NOT EXISTS idx_knowledge_chunks_media ON knowledge_chunks (media_id);
