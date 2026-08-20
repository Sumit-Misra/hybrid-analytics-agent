-- Marks chunks that are focused single-code extracts.
--
-- Retrieval and the hybrid join both prefer cards over window chunks when
-- answering "what does code X mean", because a window chunk holding a
-- dozen codes answers that question imprecisely.

BEGIN;

ALTER TABLE doc_chunks
    ADD COLUMN IF NOT EXISTS is_code_card BOOLEAN NOT NULL DEFAULT FALSE;

COMMENT ON COLUMN doc_chunks.is_code_card IS
    'TRUE for single-code extracts generated during ingestion. Prefer these when a query names a specific response code.';

CREATE INDEX IF NOT EXISTS idx_doc_chunks_code_card
    ON doc_chunks (rail, response_code) WHERE is_code_card;

COMMIT;
