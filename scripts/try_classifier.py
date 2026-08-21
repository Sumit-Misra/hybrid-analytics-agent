"""Classify a spread of questions and show what the router would do."""

from hybrid_agent.graph.classify import classify_node

QUESTIONS = [
    # Expect SQL
    "What was the failure rate for UPI transactions last quarter?",
    "How many transactions did we process in June?",
    "Which merchant category has the worst failure rate?",
    # Expect RAG
    "What does response code 91 mean?",
    "How should I triage an IMPS beneficiary bank outage?",
    "What is the difference between NEFT and RTGS?",
    # Expect HYBRID
    "Which failure code spiked most last month and what causes it?",
    "UPI failures are up this month. What is driving it?",
    "Why did our card failure rate increase in June?",
    # Expect UNSUPPORTED
    "What is the capital of France?",
    "Write me a poem about payments.",
    # Deliberately borderline
    "Tell me about UPI failures.",
    "Is code U30 a problem?",
]


def main() -> None:
    print(f"{'question':52} {'route':12} {'conf':>5}  reasoning")
    print("-" * 110)
    for question in QUESTIONS:
        result = classify_node({"question": question})
        print(
            f"{question[:50]:52} {str(result['route']):12} "
            f"{result['classification_confidence']:.2f}  "
            f"{result['classification_reasoning'][:44]}"
        )


if __name__ == "__main__":
    main()
