"""Run the golden set and export answers with their retrieved contexts.

Written as a standalone artifact so evaluation never has to import the
application. That decouples two dependency trees which genuinely conflict
here -- Ragas pins an older LangChain than the agent runs on -- and means
the evaluator cannot affect what it is measuring.

Only RAG and HYBRID pairs are exported. Ragas metrics score an answer
against retrieved contexts, and SQL-route answers have none, so scoring
them would produce numbers with nothing behind them.
"""

from __future__ import annotations

import json
from pathlib import Path

from hybrid_agent.graph.build import ask
from hybrid_agent.rag_path.retrieve import retrieve

GOLDEN = Path("eval/golden/golden_set.json")
OUTPUT = Path("eval/results/ragas_input.json")

SCORABLE_ROUTES = {"RAG", "HYBRID"}

# Ragas metrics score an answer against retrieved text. A correct refusal
# has nothing to be relevant to, so scoring one produces a low number that
# reflects the metric's assumptions rather than the system's behaviour.
# Refusals are covered by the deterministic harness instead.
SKIP_EXPECTED_REFUSALS = True


def contexts_for(state: dict, question: str) -> list[str]:
    """The chunks the answer was actually built from.

    Cited chunks are preferred. When the answer cited nothing, retrieval
    is replayed so context_recall still has something to score against --
    an ungrounded answer with no contexts would otherwise be invisible.
    """
    contexts: list[str] = []

    # The SQL result IS evidence for a hybrid answer, but it is not
    # retrieved text, so Ragas cannot see it. Without this, faithfulness
    # scores every correct hybrid answer at zero: the figures it cites
    # appear in no document chunk.
    columns = state.get("sql_columns") or []
    rows = state.get("sql_rows") or []
    if columns and rows:
        lines = [" | ".join(columns)]
        lines += [
            " | ".join("NULL" if v is None else str(v) for v in row)
            for row in rows[:10]
        ]
        contexts.append("Query result:\n" + "\n".join(lines))

    # Every retrieved chunk, not just the cited ones.
    #
    # An earlier version replayed retrieval and mapped citation index to
    # position, assuming two independent retrieval calls return the same
    # order. They do not, so a citation of [1] could resolve to an
    # unrelated chunk -- one record was scored against a document header
    # rather than the section its answer came from, giving 0.00
    # faithfulness for a correct answer.
    #
    # Faithfulness asks whether claims are supported by what was
    # retrieved, so the full retrieved set is the right context anyway.
    # Citation correctness is checked separately, in the deterministic
    # harness.
    retrieval_question = state.get("rag_focus") or question
    contexts += [chunk.content for chunk in retrieve(retrieval_question)]

    return contexts


def main() -> None:
    pairs = json.loads(GOLDEN.read_text())["pairs"]
    scorable = [
        p
        for p in pairs
        if p["expected_route"] in SCORABLE_ROUTES
        and not (SKIP_EXPECTED_REFUSALS and p.get("expect_grounded") is False)
    ]

    records = []
    for index, pair in enumerate(scorable, start=1):
        print(f"[{index}/{len(scorable)}] {pair['id']}")
        state = ask(pair["question"])

        records.append(
            {
                "id": pair["id"],
                "user_input": pair["question"],
                "response": state.get("answer", ""),
                "retrieved_contexts": contexts_for(state, pair["question"]),
                # A written reference sentence, not a bag of required
                # facts. context_recall scores whether the retrieved
                # context covers the reference, and a two-word reference
                # such as "cutoff" is not a scoreable target -- an earlier
                # run scored near-zero recall for that reason alone.
                "reference": pair.get("reference")
                or " ".join(
                    pair.get("must_contain", [])
                    + pair.get("must_contain_any", [])[:1]
                )
                or pair["question"],
                "route": str(state.get("route", "")),
                "known_weakness": bool(pair.get("known_weakness")),
            }
        )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(records, indent=2) + "\n")

    print(f"\nexported {len(records)} records to {OUTPUT}")
    print(f"  with contexts : {sum(1 for r in records if r['retrieved_contexts'])}")
    print(f"  known weakness: {sum(1 for r in records if r['known_weakness'])}")


if __name__ == "__main__":
    main()
