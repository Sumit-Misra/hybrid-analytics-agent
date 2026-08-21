"""Generate SQL for a set of questions without executing anything."""

from hybrid_agent.sql_path.generate import generate_sql

QUESTIONS = [
    # Should be answerable.
    "What was the failure rate for UPI transactions last quarter?",
    "Which failure code spiked the most last month?",
    "What is the average transaction value by rail?",
    # Should be refused: explanatory, belongs to the RAG path.
    "What does response code 91 mean?",
    # Should be refused: data not in the schema.
    "Which bank had the most failures?",
    "What is the average age of our customers?",
    # Ambiguous: should answer and record an assumption.
    "How many transactions failed with code 91?",
]


def main() -> None:
    for question in QUESTIONS:
        result = generate_sql(question)
        print("=" * 78)
        print(f"Q: {question}")
        print(f"answerable : {result.answerable}")
        print(f"reasoning  : {result.reasoning}")
        if result.resolved_ambiguity:
            print(f"ambiguity  : {result.resolved_ambiguity}")
        if result.assumptions:
            for assumption in result.assumptions:
                print(f"assumption : {assumption}")
        if result.sql:
            print("-" * 78)
            print(result.sql)
        print()


if __name__ == "__main__":
    main()
