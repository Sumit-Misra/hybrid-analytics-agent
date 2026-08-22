# Hybrid Analytics Agent

A LangGraph router that answers plain-English questions about payments data
by choosing between three paths — and reconciling two of them when a
question needs both.

**One PostgreSQL instance holds the relational tables and the pgvector
embeddings**, so retrieved documentation can be joined to aggregated
transaction data in a single SQL statement.


## Paths

| Path | For |
|------|-----|
| **SQL** | Counts, rates, rankings, trends — text-to-SQL over 250k synthetic transactions |
| **RAG** | What a code means, how to handle it — pgvector search over scheme documentation |
| **HYBRID** | Both, reconciled with a contradiction check |
| **UNSUPPORTED** | Off-topic questions, rejected without running a path |

## Architecture

```mermaid
graph TD;
    __start__([start]);
    classify(classify);
    sql(sql);
    rag(rag);
    unsupported(unsupported);
    compose(compose);
    hybrid_sql(hybrid_sql);
    hybrid_rag(hybrid_rag);
    recover_to_rag(recover_to_rag);
    recover_to_sql(recover_to_sql);
    regenerate_sql(regenerate_sql);
    regenerate_hybrid_sql(regenerate_hybrid_sql);
    __end__([end]);
    __start__ --> classify;
    classify -.-> sql;
    classify -.-> rag;
    classify -.-> hybrid_sql;
    classify -.-> unsupported;
    sql -.-> compose;
    sql -.-> recover_to_rag;
    sql -.-> regenerate_sql;
    rag -.-> compose;
    rag -.-> recover_to_sql;
    recover_to_rag --> rag;
    recover_to_sql --> sql;
    regenerate_sql --> compose;
    hybrid_sql -.-> hybrid_rag;
    hybrid_sql -.-> regenerate_hybrid_sql;
    regenerate_hybrid_sql --> hybrid_rag;
    hybrid_rag --> compose;
    compose --> __end__;
    unsupported --> __end__;
```

Dotted edges are conditional. Routing is a pure function of graph state, so
18 recovery tests run with no API calls.

## Design decisions

- **The read-only guarantee is a Postgres role, not a validator.** The
  text-to-SQL path connects with `SELECT` only, read-only transactions and a
  15s timeout. String validation is a cheap outer layer, not the boundary.
- **Hybrid questions are decomposed, not broadcast.** Sent whole, both paths
  refuse — each rejects the other's clause.
- **The hybrid path is sequential on purpose.** "What causes it?" has no
  referent until the query runs, so the documentation leg is conditioned on
  the codes SQL returned. Parallel would be faster and would break that.
- **Recovery is capped, and absent in one case.** One reroute when a path
  declines; one regeneration when a query fails. An **empty result triggers
  nothing** — "no RTGS failures last week" is a correct answer.
- **Provenance is a column.** Every chunk is `PUBLIC` or `SYNTHETIC`,
  returned with each citation; the synthetic disclosure is enforced in code.

## Evaluation

Deterministic checks gate; judged scores inform.

**20 golden pairs** derived from committed ground truth, never from agent
output. Route accuracy **100%**, core pairs **16/16**, known weaknesses
**3/4**.

**Ragas** over the 10 pairs with retrieved context: faithfulness **0.89**,
answer relevancy **0.81**, context precision **0.80**, context recall
**0.62**.

The most useful result is a disagreement: *"Why did the UPI debit fail at
the remitter bank?"* scores **faithfulness 1.00, context recall 0.00**.
Every claim is supported by the retrieved chunks; the chunk actually needed
was never retrieved. Fluent, correctly cited, wrong — and only recall
catches it.

## Known limitations

- **Paraphrased questions naming no code retrieve poorly** (rank 11, see
  `docs/retrieval_notes.md`). 216 of 304 chunks are near-identical rows from
  one UPI table and crowd the results. A corpus problem, not a ranking one.
  `weak-01` fails by design.
- **Reciprocal rank fusion was tried and rejected** — it moved a code lookup
  from rank 1 to rank 7.
- **Two NPCI sources return 403**, so IMPS coverage is a synthetic runbook.
- **Hybrid latency is ~20s** — five sequential model calls.
- **The app user is a superuser locally** (Docker bootstrap role). The
  read-only guarantee applies to a separate role.
- **Ragas needs `langchain-community<0.4`**, conflicting with LangChain 1.x,
  so it runs in its own environment against an exported artifact.

## Data

250,000 synthetic transactions across five rails, Aug 2025 – Jul 2026,
deterministic from a seed (CI asserts this). Two incidents are planted so
trend questions have verifiable answers; their measured statistics are
committed, the data is regenerated.

Documentation is public scheme references fetched from a manifest, plus
three runbooks authored for this project and labelled throughout. Nothing
derives from any employer system.

## Stack

Python 3.14, LangChain, LangGraph, PostgreSQL 17 + pgvector, FastAPI,
OpenAI, Docker Compose, Ragas, GitHub Actions.

## Running it

```bash
python3.14 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt && pip install -e .
cp .env.example .env        # add your OPENAI_API_KEY
docker compose up -d

for f in 001_schema 002_seed_response_codes 003_provenance \
         005_code_card_flag 006_more_comments; do
  ./scripts/apply_sql.sh "sql/$f.sql"
done

python scripts/generate_transactions.py && python scripts/load_transactions.py
python scripts/fetch_sources.py       # two NPCI URLs 403; expected
python scripts/extract_documents.py
python scripts/ingest_documents.py    # about USD 0.001
./scripts/apply_sql.sh sql/004_vector_index.sql

python scripts/ask.py "Which failure code spiked most last month and what causes it?"
uvicorn hybrid_agent.api.main:app --reload --port 8000
```

## Tests

```bash
pytest -q          # 122 deterministic tests, ~9s, no API calls
pytest -m llm -v   # 35 model-backed tests, a few cents
python eval/run_golden.py
```

CI runs the deterministic tier on every push; the model-backed tier runs on
demand or weekly.
