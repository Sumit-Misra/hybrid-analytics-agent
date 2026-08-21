"""Generate, validate, and execute. Prints results, not just SQL."""

from hybrid_agent.sql_path.execute import format_rows, run_question

QUESTIONS = [
    "What was the failure rate for each rail last month?",
    "Which failure code spiked the most last month?",
    "How many transactions failed with code 91?",
    "What does response code 91 mean?",
]


def main() -> None:
    for question in QUESTIONS:
        print("=" * 78)
        print(f"Q: {question}")
        outcome = run_question(question)

        if not outcome["answerable"]:
            print(f"NOT ANSWERABLE VIA SQL: {outcome['reasoning']}")
            print()
            continue

        if outcome.get("resolved_ambiguity"):
            print(f"ambiguity: {outcome['resolved_ambiguity']}")

        result = outcome["result"]
        if not result.ok:
            print(f"EXECUTION FAILED: {result.error}")
            print()
            continue

        print(f"rows: {result.row_count}  time: {result.elapsed_ms}ms")
        print("-" * 78)
        print(format_rows(result))
        print()


if __name__ == "__main__":
    main()
