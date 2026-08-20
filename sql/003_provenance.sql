-- Provenance tracking for the document corpus.
--
-- The corpus mixes published scheme documentation with runbooks authored
-- for this project. Every retrieved chunk must be traceable to one or the
-- other, so provenance is a constrained column rather than a naming
-- convention. It is returned with every citation.
--
-- Deliberately stored on documents only, not copied onto doc_chunks. A
-- denormalised copy would let pgvector filter without a join, but two
-- copies can disagree, and a chunk mislabelling its own provenance is the
-- precise failure this column exists to prevent. At corpus sizes where the
-- join cost matters, denormalise and add a trigger to keep them in sync.

BEGIN;

ALTER TABLE documents
    ADD COLUMN IF NOT EXISTS provenance TEXT NOT NULL DEFAULT 'PUBLIC';

ALTER TABLE documents
    DROP CONSTRAINT IF EXISTS documents_provenance_chk;

ALTER TABLE documents
    ADD CONSTRAINT documents_provenance_chk
        CHECK (provenance IN ('PUBLIC', 'SYNTHETIC'));

COMMENT ON COLUMN documents.provenance IS
    'PUBLIC for published scheme, regulator, bank or processor documentation. SYNTHETIC for operational runbooks authored for this project. Always surfaced with citations so a reader knows whether an answer rests on a published source.';

COMMIT;
