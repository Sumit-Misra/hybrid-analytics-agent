"""Run questions through the router and print the decision trail."""

import argparse

from hybrid_agent.graph.build import ask

PROBES = [
    # Expect: SQL, no recovery
    "What was the failure rate for each rail last month?",
    # Expect: RAG, no recovery
    "What does UPI response code U30 mean?",
    # Expect: HYBRID, both paths, reconciliation
    "Which failure code spiked most last month and what causes it?",
    # Expect: UNSUPPORTED, no path runs
    "What is the capital of France?",
    # Deliberately mis-routable: phrased quantitatively, answerable only
    # from documentation. This is the recovery probe.
    "How many different meanings does response code 91 have across rails?",
]


def show(question: str) -> None:
    print("=" * 78)
    print(f"Q: {question}")
    print("-" * 78)

    state = ask(question)

    for step in state.get("trail", []):
        print(f"  [{step.node:14}] {step.detail}")

    recoveries = state.get("recovery_count", 0)
    print(
        f"\n  route: {state.get('route')}   recoveries: {recoveries}"
        f"   regenerations: {state.get('sql_regenerations', 0)}"
    )

    print(f"\n{state.get('answer', '(no answer)')}")

    for caveat in state.get("answer_caveats", []):
        print(f"\n  caveat: {caveat}")
    print()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("question", nargs="*", help="ask one question")
    args = parser.parse_args()

    if args.question:
        show(" ".join(args.question))
    else:
        for probe in PROBES:
            show(probe)


if __name__ == "__main__":
    main()
