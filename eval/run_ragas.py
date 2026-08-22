"""Score exported answers with Ragas.

Runs in .venv-eval, NOT the application venv. Ragas requires a
langchain-community release predating the removal of
langchain_community.chat_models.vertexai, while the application runs on
LangChain 1.x with a newer one. Rather than downgrade the service to suit
its evaluator, this reads eval/results/ragas_input.json and never imports
the application.

    python3.14 -m venv .venv-eval
    .venv-eval/bin/pip install -r requirements-eval.txt
    python eval/export_for_ragas.py          # application venv
    .venv-eval/bin/python eval/run_ragas.py  # evaluation venv

These scores inform; they do not gate. A build should not fail because a
judge model returned 0.78 instead of 0.81. The deterministic harness in
eval/run_golden.py is the gate.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

INPUT = Path("eval/results/ragas_input.json")
OUTPUT = Path("eval/results/ragas_scores.json")


def main() -> None:
    load_dotenv()
    if not os.environ.get("OPENAI_API_KEY"):
        sys.exit("OPENAI_API_KEY not set")

    if not INPUT.exists():
        sys.exit(f"{INPUT} not found. Run eval/export_for_ragas.py first.")

    import warnings

    from langchain_openai import ChatOpenAI, OpenAIEmbeddings
    from ragas import evaluate
    from ragas.dataset_schema import EvaluationDataset, SingleTurnSample
    from ragas.embeddings import LangchainEmbeddingsWrapper
    from ragas.llms import LangchainLLMWrapper

    # Deliberately the deprecated import path.
    #
    # Ragas 0.4.3 is mid-migration. Metrics have moved to
    # ragas.metrics.collections and the old location warns about removal
    # in v1.0 -- but evaluate() validates metrics against the legacy
    # ragas.metrics.base.Metric class, and the collections classes do not
    # subclass it. Passing them raises "All metrics must be initialised
    # metric objects" even when correctly constructed.
    #
    # In a library mid-rewrite, "not deprecated" and "works with the
    # current entry point" are different properties. Revisit at v1.0.
    from ragas.metrics import (
        Faithfulness,
        LLMContextPrecisionWithReference,
        LLMContextRecall,
        ResponseRelevancy,
    )

    warnings.filterwarnings("ignore", category=DeprecationWarning)

    records = json.loads(INPUT.read_text())

    samples = [
        SingleTurnSample(
            user_input=r["user_input"],
            response=r["response"],
            retrieved_contexts=r["retrieved_contexts"],
            reference=r["reference"],
        )
        for r in records
    ]

    judge = LangchainLLMWrapper(
        ChatOpenAI(
            model=os.environ.get("OPENAI_CHAT_MODEL", "gpt-4o-mini"),
            temperature=0,
        )
    )
    embedder = LangchainEmbeddingsWrapper(
        OpenAIEmbeddings(
            model=os.environ.get("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small")
        )
    )

    metrics = [
        Faithfulness(),
        ResponseRelevancy(),
        LLMContextPrecisionWithReference(),
        LLMContextRecall(),
    ]

    result = evaluate(
        dataset=EvaluationDataset(samples=samples),
        metrics=metrics,
        llm=judge,
        embeddings=embedder,
        raise_exceptions=False,
    )

    frame = result.to_pandas()
    frame.insert(0, "id", [r["id"] for r in records])
    frame.insert(1, "known_weakness", [r["known_weakness"] for r in records])

    metric_columns = [
        c
        for c in frame.columns
        if c not in ("id", "known_weakness", "user_input", "response",
                     "retrieved_contexts", "reference")
    ]

    core = frame[~frame["known_weakness"]]

    summary = {
        "records": len(frame),
        "overall": {c: round(float(frame[c].mean()), 4) for c in metric_columns},
        "excluding_known_weaknesses": {
            c: round(float(core[c].mean()), 4) for c in metric_columns
        },
    }

    OUTPUT.write_text(
        json.dumps(
            {
                "summary": summary,
                "per_record": frame[
                    ["id", "known_weakness", *metric_columns]
                ].to_dict(orient="records"),
            },
            indent=2,
            default=str,
        )
        + "\n"
    )

    print("\n" + "=" * 62)
    print(f"{'metric':26} {'all':>10} {'core only':>12}")
    print("-" * 62)
    for column in metric_columns:
        print(
            f"{column:26} {summary['overall'][column]:10.4f} "
            f"{summary['excluding_known_weaknesses'][column]:12.4f}"
        )
    print("-" * 62)
    print(f"written to {OUTPUT}")

    print("\nper record:")
    for row in frame.itertuples():
        marker = " (known weakness)" if row.known_weakness else ""
        scores = " ".join(
            f"{c.split('_')[0][:5]}={getattr(row, c):.2f}" for c in metric_columns
        )
        print(f"  {row.id:10} {scores}{marker}")


if __name__ == "__main__":
    main()
