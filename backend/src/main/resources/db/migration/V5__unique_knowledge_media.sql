-- Keep all historical analyses. A media item retains its current source or its latest binding.
UPDATE knowledge_documents SET media_id = NULL
WHERE id IN (
    SELECT id FROM (
        SELECT d.id, ROW_NUMBER() OVER (
            PARTITION BY d.media_id ORDER BY
              CASE WHEN m.video_url = d.upload_url THEN 0 ELSE 1 END,
              d.updated_at DESC, d.id DESC
        ) AS binding_rank
        FROM knowledge_documents d LEFT JOIN media_items m ON d.media_id = m.id
        WHERE d.media_id IS NOT NULL
    ) ranked WHERE binding_rank > 1
);

UPDATE knowledge_chunks SET media_id = NULL
WHERE media_id IS NOT NULL AND knowledge_id IN
    (SELECT id FROM knowledge_documents WHERE media_id IS NULL);

CREATE UNIQUE INDEX uk_knowledge_documents_media ON knowledge_documents(media_id);
