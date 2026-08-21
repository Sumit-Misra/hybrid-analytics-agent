"""Find questions that actually trigger a reroute.

The reroute edge needs the classifier to choose one path while that path
reports it cannot answer. Rather than assume which phrasings produce that
disagreement, try a batch and measure.

Candidates sound quantitative but are answerable only from documentation,
or the reverse.
"""

from hybrid_agent.graph.build import ask

CANDIDATES = [
    # Quantitative phrasing, documentation content.
    "How long should I wait before retrying IMPS code 91?",
    "How many retries does the scheme permit for a UPI debit timeout?",
    "What percentage of card declines are retriable?",
    "How many different banks appear in the transaction data?",
    "How many rails support real-time settlement?",
    # Explanatory phrasing, transaction content.
    "Explain the trend in our UPI failure rate.",
    "Tell me what our worst merchant category looks like.",
]


def main() -> None:
    print(f"{'question':52} {'route':12} {'recov':>5} {'regen':>5}  trail")
    print("-" * 118)

    for question in CANDIDATES:
        state = ask(question)
        nodes = " > ".join(step.node for step in state.get("trail", []))
        print(
            f"{question[:50]:52} {str(state.get('route')):12} "
            f"{state.get('recovery_count', 0):5} "
            f"{state.get('sql_regenerations', 0):5}  {nodes}"
        )

    print("\nA reroute shows as a 'recover' node in the trail.")


if __name__ == "__main__":
    main()
