-- Additional column comments. These feed schema grounding via
-- introspection, so a comment here is prompt content.

BEGIN;

COMMENT ON COLUMN transactions.transaction_id IS
    'Primary key. One row per payment attempt. Use COUNT(*) rather than counting this column.';
COMMENT ON COLUMN transactions.rail IS
    'Payment scheme the transaction was routed over. Response codes are namespaced by this column.';
COMMENT ON COLUMN transactions.currency IS
    'ISO 4217 currency code, CHAR(3). All rows are INR, so currency filtering is never needed.';
COMMENT ON COLUMN response_codes.code IS
    'Scheme response code, unique only within a rail. Part of the composite primary key (rail, code).';
COMMENT ON COLUMN response_codes.short_description IS
    'Human-readable meaning of the code. Select this when a question asks what a code means.';

COMMIT;
