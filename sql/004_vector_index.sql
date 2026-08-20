-- HNSW index over the chunk embeddings.
--
-- Built after the corpus is loaded rather than at table creation: bulk
-- building produces a better-connected graph than incremental insertion,
-- and is faster.
--
-- vector_cosine_ops must match the distance operator used at query time
-- (<=>). If they disagree Postgres silently ignores the index and falls
-- back to a sequential scan over every vector, with no error raised.
--
-- m: edges per node. ef_construction: candidate list size while building.
-- Higher values give better recall at the cost of build time and memory.
-- These are pgvector's defaults, appropriate for a corpus this size.

CREATE INDEX IF NOT EXISTS idx_doc_chunks_embedding_hnsw
    ON doc_chunks USING hnsw (embedding vector_cosine_ops)
    WITH (m = 16, ef_construction = 64);

ANALYZE doc_chunks;
