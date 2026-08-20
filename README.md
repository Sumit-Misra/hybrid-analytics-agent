# Hybrid Analytics Agent

A LangGraph router agent that answers plain-English questions about payments
data by choosing between three paths:

- **Text-to-SQL** — quantitative questions, answered from a Postgres
  transactions table.
- **RAG** — explanatory questions, answered from public payment-scheme
  documentation embedded in pgvector.
- **Hybrid** — questions needing both, run in parallel and reconciled into a
  single grounded answer.

A single Postgres instance holds both the relational tables and the vector
index.

Status: in development. Full documentation lands in Session 8.
