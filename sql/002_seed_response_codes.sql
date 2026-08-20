-- Reference data for response_codes.
-- Idempotent: safe to re-run, updates in place.
--
-- Provenance:
--   CARD  - ISO 8583 field 39 response codes (public, long-standing).
--   UPI   - NPCI response codes (public; verify against the ingested spec).
--   IMPS  - NFS/NPCI-style codes (public, smaller set).
--   NEFT  - SYNTHETIC placeholders. NEFT is a batch rail and does not
--   RTGS    expose per-attempt response codes in this shape. Included so
--           the fact table has a complete FK target across all rails.

BEGIN;

INSERT INTO response_codes (rail, code, short_description, category, is_retriable) VALUES
-- ----- CARD (ISO 8583 field 39) -----
('CARD', '00', 'Approved or completed successfully',        'SUCCESS',            FALSE),
('CARD', '05', 'Do not honour',                             'ISSUER_DECLINE',     FALSE),
('CARD', '12', 'Invalid transaction',                       'VALIDATION',         FALSE),
('CARD', '13', 'Invalid amount',                            'VALIDATION',         FALSE),
('CARD', '14', 'Invalid card number',                       'VALIDATION',         FALSE),
('CARD', '41', 'Lost card, pick up',                        'RISK',               FALSE),
('CARD', '43', 'Stolen card, pick up',                      'RISK',               FALSE),
('CARD', '51', 'Insufficient funds',                        'INSUFFICIENT_FUNDS', TRUE),
('CARD', '54', 'Expired card',                              'VALIDATION',         FALSE),
('CARD', '57', 'Transaction not permitted to cardholder',   'ISSUER_DECLINE',     FALSE),
('CARD', '61', 'Exceeds withdrawal amount limit',           'LIMIT',              TRUE),
('CARD', '62', 'Restricted card',                           'RISK',               FALSE),
('CARD', '65', 'Exceeds withdrawal frequency limit',        'LIMIT',              TRUE),
('CARD', '91', 'Issuer or switch inoperative',              'TECHNICAL',          TRUE),
('CARD', '96', 'System malfunction',                        'TECHNICAL',          TRUE),

-- ----- UPI (NPCI) -----
-- Descriptions verified against the Axis Bank UPI response code reference.
-- See data/sources/upi_seed_descriptions.json, enforced by
-- tests/test_seed_matches_corpus.py.
('UPI',  '00',  'Success',                                            'SUCCESS',            FALSE),
('UPI',  'B3',  'Transaction not permitted to the account',           'ISSUER_DECLINE',     FALSE),
('UPI',  'U16', 'Risk threshold exceeded',                            'RISK',               FALSE),
('UPI',  'U28', 'PSP not available',                                  'TECHNICAL',          TRUE),
('UPI',  'U30', 'Debit has been failed',                              'TECHNICAL',          TRUE),
('UPI',  'U67', 'Debit timeout',                                      'TIMEOUT',            TRUE),
('UPI',  'U69', 'Collect expired',                                    'TIMEOUT',            FALSE),
('UPI',  'X6',  'Invalid merchant (acquirer)',                        'VALIDATION',         FALSE),
('UPI',  'XH',  'Account does not exist (remitter)',                  'VALIDATION',         FALSE),
('UPI',  'Z9',  'Insufficient funds in customer (remitter) account',  'INSUFFICIENT_FUNDS', TRUE),
('UPI',  'ZA',  'Transaction declined',                               'ISSUER_DECLINE',     FALSE),
('UPI',  'ZI',  'Suspected fraud, decline / transactions declined based on risk score by beneficiary', 'RISK', FALSE),
('UPI',  'ZM',  'Invalid MPIN',                                       'VALIDATION',         FALSE),

-- ----- IMPS (NFS/NPCI style) -----
('IMPS', '00',  'Transaction successful',                   'SUCCESS',            FALSE),
('IMPS', '51',  'Insufficient funds',                       'INSUFFICIENT_FUNDS', TRUE),
('IMPS', '91',  'Beneficiary bank not available',           'TECHNICAL',          TRUE),
('IMPS', '92',  'Invalid beneficiary account or IFSC',      'VALIDATION',         FALSE),
('IMPS', '96',  'System malfunction at switch',             'TECHNICAL',          TRUE),
('IMPS', 'B1',  'Transaction limit exceeded',               'LIMIT',              TRUE),

-- ----- NEFT (SYNTHETIC placeholders) -----
('NEFT', '00',  'Settled in batch',                         'SUCCESS',            FALSE),
('NEFT', 'N01', 'Beneficiary account closed or frozen',     'VALIDATION',         FALSE),
('NEFT', 'N02', 'Batch cutoff missed, deferred',            'TIMEOUT',            TRUE),
('NEFT', 'N03', 'Insufficient balance at cutoff',           'INSUFFICIENT_FUNDS', TRUE),

-- ----- RTGS (SYNTHETIC placeholders) -----
('RTGS', '00',  'Settled in real time',                     'SUCCESS',            FALSE),
('RTGS', 'R01', 'Below RTGS minimum threshold',             'VALIDATION',         FALSE),
('RTGS', 'R02', 'Settlement window closed',                 'TIMEOUT',            TRUE),
('RTGS', 'R03', 'Insufficient settlement balance',          'INSUFFICIENT_FUNDS', TRUE)

ON CONFLICT (rail, code) DO UPDATE SET
    short_description = EXCLUDED.short_description,
    category          = EXCLUDED.category,
    is_retriable      = EXCLUDED.is_retriable;

COMMIT;
