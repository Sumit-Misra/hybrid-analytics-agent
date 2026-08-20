-- Hybrid Analytics Agent - core schema.
-- Applied by scripts/apply_sql.sh. Safe to re-run.

BEGIN;

-- ---------------------------------------------------------------------
-- response_codes: the shared vocabulary between the SQL path and the
-- RAG path. Both transactions and doc_chunks key into this table, which
-- is what makes the hybrid path a JOIN rather than a Python merge.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS response_codes (
    rail                TEXT    NOT NULL,
    code                TEXT    NOT NULL,
    short_description   TEXT    NOT NULL,
    category            TEXT    NOT NULL,
    is_retriable        BOOLEAN NOT NULL DEFAULT FALSE,

    CONSTRAINT response_codes_pk
        PRIMARY KEY (rail, code),
    CONSTRAINT response_codes_rail_chk
        CHECK (rail IN ('UPI', 'IMPS', 'NEFT', 'RTGS', 'CARD')),
    CONSTRAINT response_codes_category_chk
        CHECK (category IN ('SUCCESS', 'ISSUER_DECLINE', 'INSUFFICIENT_FUNDS',
                            'TECHNICAL', 'RISK', 'VALIDATION', 'LIMIT', 'TIMEOUT'))
);

COMMENT ON TABLE  response_codes IS
    'Reference table of payment scheme response codes. Codes are namespaced per rail: card code 05 and UPI code Z9 are unrelated vocabularies.';
COMMENT ON COLUMN response_codes.category IS
    'Coarse grouping used for trend analysis. TECHNICAL and TIMEOUT indicate infrastructure problems; ISSUER_DECLINE and INSUFFICIENT_FUNDS indicate customer-side outcomes.';
COMMENT ON COLUMN response_codes.is_retriable IS
    'TRUE when the scheme permits a retry of the same transaction.';

-- ---------------------------------------------------------------------
-- transactions: the fact table for the text-to-SQL path.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS transactions (
    transaction_id      UUID        PRIMARY KEY,
    occurred_at         TIMESTAMPTZ NOT NULL,
    rail                TEXT        NOT NULL,
    amount_minor        BIGINT      NOT NULL,
    currency            CHAR(3)     NOT NULL DEFAULT 'INR',
    amount              NUMERIC(18,2)
        GENERATED ALWAYS AS ((amount_minor::NUMERIC / 100)::NUMERIC(18,2)) STORED,
    status              TEXT        NOT NULL,
    response_code       TEXT        NOT NULL,
    merchant_category   TEXT        NOT NULL,

    CONSTRAINT transactions_rail_chk
        CHECK (rail IN ('UPI', 'IMPS', 'NEFT', 'RTGS', 'CARD')),
    CONSTRAINT transactions_status_chk
        CHECK (status IN ('SUCCESS', 'FAILED', 'PENDING', 'REVERSED')),
    CONSTRAINT transactions_amount_chk
        CHECK (amount_minor > 0),
    CONSTRAINT transactions_response_code_fk
        FOREIGN KEY (rail, response_code)
        REFERENCES response_codes (rail, code)
);

COMMENT ON TABLE  transactions IS
    'One row per payment attempt. Synthetic data; not derived from any production system.';
COMMENT ON COLUMN transactions.occurred_at IS
    'Timestamp of the payment attempt, with timezone. Use this column for all time filtering.';
COMMENT ON COLUMN transactions.amount_minor IS
    'Transaction value in the minor unit of the currency (paise for INR). Integer, to avoid floating point error.';
COMMENT ON COLUMN transactions.amount IS
    'Transaction value in the major unit (rupees), derived from amount_minor. Use this column for human-facing sums and averages.';
COMMENT ON COLUMN transactions.status IS
    'Final outcome of the attempt. Failure rate is computed as the share of rows where status = FAILED.';
COMMENT ON COLUMN transactions.response_code IS
    'Scheme response code. Join to response_codes on BOTH rail and code.';
COMMENT ON COLUMN transactions.merchant_category IS
    'Merchant category description, for example GROCERY, FUEL, TRAVEL, UTILITIES.';

CREATE INDEX IF NOT EXISTS idx_transactions_occurred_at
    ON transactions (occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_transactions_rail_status_time
    ON transactions (rail, status, occurred_at DESC);
CREATE INDEX IF NOT EXISTS idx_transactions_response_code
    ON transactions (rail, response_code);
CREATE INDEX IF NOT EXISTS idx_transactions_merchant_category
    ON transactions (merchant_category);

-- ---------------------------------------------------------------------
-- documents: provenance for the RAG corpus. Every answer the RAG path
-- produces must be traceable back to a row here.
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS documents (
    document_id     UUID        PRIMARY KEY,
    title           TEXT        NOT NULL,
    source_name     TEXT        NOT NULL,
    source_url      TEXT,
    doc_type        TEXT        NOT NULL,
    published_on    DATE,
    content_sha256  TEXT        NOT NULL UNIQUE,
    ingested_at     TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT documents_doc_type_chk
        CHECK (doc_type IN ('SPECIFICATION', 'CIRCULAR', 'REFERENCE', 'FAQ'))
);

COMMENT ON TABLE  documents IS
    'One row per ingested source document. All sources are public: scheme specifications, regulator circulars, and public code references.';
COMMENT ON COLUMN documents.content_sha256 IS
    'SHA-256 of the raw document text. UNIQUE, so re-running ingestion on an unchanged file is a no-op instead of creating duplicate chunks.';

-- ---------------------------------------------------------------------
-- doc_chunks: retrievable units. Holds both the dense embedding and a
-- lexical tsvector, because embeddings are unreliable on bare
-- alphanumeric codes like "91".
-- ---------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS doc_chunks (
    chunk_id        BIGINT      GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id     UUID        NOT NULL
        REFERENCES documents (document_id) ON DELETE CASCADE,
    chunk_index     INTEGER     NOT NULL,
    content         TEXT        NOT NULL,
    token_count     INTEGER,
    rail            TEXT,
    response_code   TEXT,
    embedding       VECTOR(1536),
    content_tsv     TSVECTOR
        GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),

    CONSTRAINT doc_chunks_document_index_uq
        UNIQUE (document_id, chunk_index),
    CONSTRAINT doc_chunks_rail_chk
        CHECK (rail IS NULL OR rail IN ('UPI', 'IMPS', 'NEFT', 'RTGS', 'CARD')),
    CONSTRAINT doc_chunks_response_code_fk
        FOREIGN KEY (rail, response_code)
        REFERENCES response_codes (rail, code)
);

COMMENT ON TABLE  doc_chunks IS
    'Chunked document text with embeddings. Chunks tagged with a rail and response_code can be joined directly to aggregated transaction data.';
COMMENT ON COLUMN doc_chunks.embedding IS
    'Dense embedding, 1536 dimensions, matching OpenAI text-embedding-3-small. Changing the embedding model requires changing this dimension and re-embedding the corpus.';
COMMENT ON COLUMN doc_chunks.response_code IS
    'Optional tag extracted during ingestion. NULL for general narrative chunks. This is the join key for the hybrid path.';

CREATE INDEX IF NOT EXISTS idx_doc_chunks_document
    ON doc_chunks (document_id);
CREATE INDEX IF NOT EXISTS idx_doc_chunks_response_code
    ON doc_chunks (rail, response_code);
CREATE INDEX IF NOT EXISTS idx_doc_chunks_tsv
    ON doc_chunks USING GIN (content_tsv);

-- The HNSW vector index is deliberately NOT created here. It is built in
-- sql/003_vector_index.sql after the corpus is loaded, which produces a
-- better-tuned graph than incremental insertion.

COMMIT;
