# Retrieval design notes

Conclusions from measuring retrieval against the corpus, not from
assumption. `scripts/diagnose_retrieval.py` reproduces every number here.

## Corpus composition

| Rail | Chunks | Share |
|------|--------|-------|
| UPI  | 216    | 71.1% |
| CARD | 65     | 21.4% |
| IMPS | 9      | 3.0%  |
| RTGS | 7      | 2.3%  |
| NEFT | 7      | 2.3%  |

The imbalance is a consequence of sourcing: the UPI reference is a 46-page
code table, while the IMPS, NEFT and RTGS runbooks are a few pages of
prose each. Two NPCI sources were unavailable (HTTP 403).

## What was measured

Rank of the correct chunk, lower is better.

| Query | Dense | Lexical | RRF fused | Rail-filtered |
|-------|-------|---------|-----------|---------------|
| "why did the UPI debit fail at the remitter bank?" | 12 | 10 | 10 | 11 |
| "what does UPI response code U30 mean?" | 1 | 1 | 1 | 1 |
| "what does response code 91 mean for cards?" | 1 | 28 | 7 | 1 |
| "what should I do when IMPS returns 91?" | 23 | miss | 24 | 6 |

## Decisions

**Dense retrieval, no fusion.** Reciprocal rank fusion was tried and
rejected. Blending a strong dense ranking with a weak lexical one degraded
results: the card query fell from rank 1 to rank 7. Fusion helps when both
signals are comparably good, and here they are not.

**Pre-filter on rail when the query names one.** `doc_chunks.rail` is
populated at ingestion. Filtering before ranking moved IMPS 91 from 23rd
to 6th. The cause is crowding rather than mis-ranking: UPI chunks are
semantically close to almost any payments question and dominate top-k
regardless of what was asked.

**Code cards.** Each seeded code gets a focused single-code extract,
flagged `is_code_card`. An earlier version included several following
lines for context; that averaged the embedding across neighbouring codes
and the card failed to surface at all. Cards now stop at the next code.

## Known limitation

Paraphrased queries that do not name a code rank around 11th even with
rail filtering, because within UPI the target competes against 216
near-identical table rows. This is a corpus composition problem, not a
ranking algorithm problem. The fix is prose documentation for UPI and CARD
codes comparable to the IMPS, NEFT and RTGS runbooks — the rails whose
prose retrieves well. Not addressed here.
