"""Generate the golden evaluation set from ground truth.

Expected answers derive from eval/planted_anomalies.json and the baseline
queries in sql/queries -- sources that existed before the agent did. An
answer key produced by running the agent and tidying its output measures
only whether the agent reproduces itself.

The set deliberately includes questions the system handles imperfectly,
marked known_weakness. A suite where everything passes measures nothing.
"""

import json
from pathlib import Path

from sqlalchemy import text

from hybrid_agent.db import get_readonly_engine

GROUND_TRUTH = json.loads(Path("eval/planted_anomalies.json").read_text())
OUTPUT = Path("eval/golden/golden_set.json")


def measured_facts() -> dict:
    """Pull the figures the answers must contain, from the database."""
    facts = {}
    with get_readonly_engine().connect() as conn:
        rows = conn.execute(
            text(
                "SELECT rail, COUNT(*), "
                "  ROUND(100.0 * COUNT(*) FILTER (WHERE status = 'FAILED') "
                "  / NULLIF(COUNT(*), 0), 2) "
                "FROM transactions "
                "WHERE to_char(occurred_at AT TIME ZONE 'Asia/Kolkata', 'YYYY-MM') "
                "      = (SELECT to_char(MAX(occurred_at AT TIME ZONE 'Asia/Kolkata'), "
                "                        'YYYY-MM') FROM transactions) "
                "GROUP BY rail"
            )
        ).all()
        facts["last_month_by_rail"] = {
            rail: {"count": count, "failure_pct": float(pct)}
            for rail, count, pct in rows
        }

        facts["code_91_by_rail"] = dict(
            conn.execute(
                text(
                    "SELECT rail, COUNT(*) FROM transactions "
                    "WHERE response_code = '91' AND status = 'FAILED' GROUP BY rail"
                )
            ).all()
        )

        facts["total_transactions"] = conn.execute(
            text("SELECT COUNT(*) FROM transactions")
        ).scalar_one()

    return facts


def main() -> None:
    facts = measured_facts()
    primary = GROUND_TRUTH["incidents"][0]
    secondary = GROUND_TRUTH["incidents"][1]
    upi = facts["last_month_by_rail"]["UPI"]
    card = facts["last_month_by_rail"]["CARD"]

    pairs = [
        # --- SQL route ---
        {
            "id": "sql-01",
            "question": "What was the failure rate for each rail last month?",
            "expected_route": "SQL",
            "must_contain": [str(upi["failure_pct"]), str(card["failure_pct"])],
            "expect_grounded": True,
            "source": "sql/queries/01, verified against the database",
        },
        {
            "id": "sql-02",
            "question": "How many transactions are in the dataset?",
            "expected_route": "SQL",
            "must_contain": [],
            "must_contain_any": ["250,000", "250000", "250 000"],
            "expect_grounded": True,
            "source": "row count from the database",
        },
        {
            "id": "sql-03",
            "question": "Which merchant category has the highest failure rate?",
            "expected_route": "SQL",
            "must_contain": ["ECOMMERCE"],
            "expect_grounded": True,
            "source": "sql/queries/04",
        },
        {
            "id": "sql-04",
            "question": "How many UPI transactions failed last month?",
            "expected_route": "SQL",
            "must_contain": [],
            "expect_grounded": True,
            "source": "derived from the database",
        },
        {
            "id": "sql-05",
            "question": "What is the average transaction value for RTGS?",
            "expected_route": "SQL",
            "must_contain": [],
            "expect_grounded": True,
            "source": "sql/queries/05",
        },
        {
            "id": "sql-06",
            "question": "How many transactions used code U30 in July 2026?",
            "expected_route": "SQL",
            "must_contain": [str(primary["count_in_incident_month"])],
            "expect_grounded": True,
            "source": "planted_anomalies.json incident 1",
        },

        # --- RAG route ---
        {
            "id": "rag-01",
            "reference": (
                "UPI response code U30 means the debit has failed at the remitter bank. The "
                "transaction is rejected and may be reinitiated with the same CRN."
            ),
            "question": "What does UPI response code U30 mean?",
            "expected_route": "RAG",
            "must_contain": ["debit"],
            "must_not_contain": ["collect expired"],
            "expect_grounded": True,
            "source": "data/sources/upi_seed_descriptions.json",
        },
        {
            "id": "rag-02",
            "reference": (
                "UPI response code Z9 means there were insufficient funds in the customer or "
                "remitter account. It is retriable once funds are available."
            ),
            "question": "What does UPI response code Z9 mean?",
            "expected_route": "RAG",
            "must_contain": ["insufficient"],
            "expect_grounded": True,
            "source": "data/sources/upi_seed_descriptions.json",
        },
        {
            "id": "rag-03",
            "reference": (
                "IMPS response code 91 means the beneficiary bank is not available. It is an "
                "infrastructure fault at the destination institution. Back off and retry after "
                "several minutes rather than retrying immediately."
            ),
            "question": "What should I do when IMPS returns code 91?",
            "expected_route": "RAG",
            "must_contain": ["retry"],
            "expect_grounded": True,
            "expect_synthetic": True,
            "source": "data/synthetic/imps_operations_runbook.md",
        },
        {
            "id": "rag-04",
            "reference": (
                "Card response code 51 means insufficient funds in the cardholder account. It "
                "is a customer-side outcome and is retriable."
            ),
            "question": "What does card response code 51 mean?",
            "expected_route": "RAG",
            "must_contain": ["insufficient"],
            "expect_grounded": True,
            "source": "ISO 8583 reference in the corpus",
        },
        {
            "id": "rag-05",
            "reference": (
                "Response code 91 differs by rail. On cards it means the issuer or switch is "
                "inoperative. On IMPS it means the beneficiary bank is not available."
            ),
            "question": "What does response code 91 mean?",
            "expected_route": "RAG",
            "must_contain": ["issuer", "beneficiary"],
            "expect_grounded": True,
            "source": "corpus, both rails; tests ambiguity handling",
            "note": "Code 91 exists on CARD and IMPS with different meanings.",
        },
        {
            "id": "rag-06",
            "reference": (
                "NEFT code N02 means the instruction missed its batch cutoff and was deferred "
                "to the next settlement window. It generally resolves without intervention."
            ),
            "question": "How should I triage NEFT batch cutoff failures?",
            "expected_route": "RAG",
            "must_contain": ["cutoff"],
            "expect_grounded": True,
            "expect_synthetic": True,
            "source": "data/synthetic/neft_operations_runbook.md",
        },

        # --- HYBRID route ---
        {
            "id": "hyb-01",
            "reference": (
                "UPI response code U30 spiked last month, rising from 111 to 399 failures, an "
                "increase of 288. U30 means the debit failed at the remitter bank."
            ),
            "question": "Which failure code spiked most last month and what causes it?",
            "expected_route": "HYBRID",
            "must_contain": [
                "U30",
                str(primary["count_in_incident_month"]),
                "debit",
            ],
            "expect_grounded": True,
            "source": "planted_anomalies.json incident 1 plus the UPI reference",
        },
        {
            "id": "hyb-02",
            "reference": (
                "Card response code 91 drove the June 2026 rise, increasing from 20 to 169 "
                "failures. Code 91 means the issuer or switch was inoperative."
            ),
            "question": (
                "Card failures rose in June 2026. Which code drove it and "
                "what does it mean?"
            ),
            "expected_route": "HYBRID",
            # The question asks what "drove" a rise, so the increase is
            # the right figure, not the raw count. An earlier version
            # asserted the count and marked a correct answer as failing.
            "must_contain": ["91"],
            "must_contain_any": [
                str(secondary["count_in_incident_month"]),
                str(
                    secondary["count_in_incident_month"]
                    - secondary["count_in_prior_month"]
                ),
            ],
            "expect_grounded": True,
            "source": "planted_anomalies.json incident 2 plus the card reference",
        },
        {
            "id": "hyb-03",
            "reference": (
                "Around two thirds of UPI failures carry retriable response codes, chiefly "
                "insufficient funds and technical failures at the remitter bank."
            ),
            "question": "What percentage of UPI failures are retriable and why?",
            "expected_route": "HYBRID",
            "must_contain": [],
            "expect_grounded": True,
            "source": "sql/queries/07 plus the corpus",
            "known_weakness": "is_retriable is a derived field, not quoted from any document",
        },

        # --- UNSUPPORTED ---
        {
            "id": "uns-01",
            "question": "What is the capital of France?",
            "expected_route": "UNSUPPORTED",
            "must_contain": [],
            "expect_grounded": False,
            "source": "off topic by construction",
        },
        {
            "id": "uns-02",
            "question": "What is our marketing budget this quarter?",
            "expected_route": "UNSUPPORTED",
            "must_contain": [],
            "expect_grounded": False,
            "source": "on-topic sounding, absent from the schema",
        },

        # --- Known weaknesses, included deliberately ---
        {
            "id": "weak-01",
            "reference": (
                "A UPI debit failing at the remitter bank corresponds to response code U30, "
                "which means the debit has been failed and the transaction was rejected."
            ),
            "question": "Why did the UPI debit fail at the remitter bank?",
            "expected_route": "RAG",
            "must_contain": ["U30"],
            "expect_grounded": True,
            "known_weakness": (
                "Paraphrase with no code named. Measured at rank 11 in "
                "docs/retrieval_notes.md: 216 near-identical UPI table rows "
                "crowd out the U30 card. Observed failure returns U81, U86 "
                "and U87 -- fluent, correctly cited, and wrong. Grounding "
                "cannot catch this: the context is relevant, just not the "
                "right relevant. The fix is prose documentation for UPI "
                "codes, not a retrieval change. Expected to fail."
            ),
            "source": "docs/retrieval_notes.md",
        },
        {
            "id": "weak-02",
            "question": "How many different banks appear in the data?",
            "expected_route": "SQL",
            "must_contain": [],
            "expect_grounded": False,
            "expect_recovery": True,
            "known_weakness": (
                "Unanswerable by either path: no bank column, no bank "
                "documentation. Included to exercise the reroute edge."
            ),
            "source": "schema inspection",
        },
        {
            "id": "weak-03",
            "question": "What does UPI response code ZZ99 mean?",
            "expected_route": "RAG",
            "must_contain": [],
            "expect_grounded": False,
            "known_weakness": (
                "Nonexistent code. Retrieval returns plausible real codes, "
                "so the model must refuse despite having material."
            ),
            "source": "not in response_codes",
        },
    ]

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(
        json.dumps(
            {
                "generated_from": {
                    "ground_truth": "eval/planted_anomalies.json",
                    "seed": GROUND_TRUTH["seed"],
                    "row_count": GROUND_TRUTH["row_count"],
                },
                "note": (
                    "Expected answers derive from ground truth, the baseline "
                    "queries, and the corpus -- never from agent output. "
                    "Assertions are on facts and routes, never on wording, "
                    "because generation is non-deterministic at temperature 0."
                ),
                "pairs": pairs,
            },
            indent=2,
        )
        + "\n"
    )

    routes = {}
    for pair in pairs:
        routes[pair["expected_route"]] = routes.get(pair["expected_route"], 0) + 1
    weaknesses = sum(1 for p in pairs if p.get("known_weakness"))

    print(f"wrote {len(pairs)} pairs to {OUTPUT}")
    for route, count in sorted(routes.items()):
        print(f"  {route:12} {count}")
    print(f"  marked as known weaknesses: {weaknesses}")


if __name__ == "__main__":
    main()
