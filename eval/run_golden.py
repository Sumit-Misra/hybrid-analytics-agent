"""Run the golden set and score deterministically.

Two-layer evaluation. This layer is objective: did the router pick the
expected path, do the required facts appear, is the answer grounded when
it should be, are the citations valid. No model judgement, so results are
comparable across runs and cheap enough to gate CI.

Ragas runs separately and informs rather than gates. A build should not
fail because a judge model scored 0.78 instead of 0.81.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from hybrid_agent.graph.build import ask

GOLDEN = Path("eval/golden/golden_set.json")
RESULTS = Path("eval/results")


def check(pair: dict, state: dict) -> dict:
    answer = (state.get("answer") or "").lower()
    route = str(state.get("route", ""))
    failures: list[str] = []

    if route != pair["expected_route"]:
        failures.append(f"route {route}, expected {pair['expected_route']}")

    for needle in pair.get("must_contain", []):
        if needle.lower() not in answer:
            failures.append(f"missing {needle!r}")

    alternatives = pair.get("must_contain_any")
    if alternatives and not any(a.lower() in answer for a in alternatives):
        failures.append(f"none of {alternatives} present")

    for banned in pair.get("must_not_contain", []):
        if banned.lower() in answer:
            failures.append(f"contains {banned!r}")

    grounded = bool(state.get("rag_grounded")) or bool(state.get("sql_row_count"))
    if pair.get("expect_grounded") and not grounded and route != "UNSUPPORTED":
        failures.append("expected a grounded answer, got none")
    if pair.get("expect_grounded") is False and grounded:
        failures.append("expected no answer, but one was produced")

    if pair.get("expect_synthetic") and not state.get("rag_used_synthetic"):
        failures.append("expected a synthetic source, none cited")

    if pair.get("expect_recovery") and not state.get("recovery_count"):
        failures.append("expected a reroute, none occurred")

    citations = state.get("rag_citations") or []
    if pair.get("expect_grounded") and route in ("RAG", "HYBRID") and not citations:
        if state.get("rag_grounded"):
            failures.append("grounded but no citations returned")

    return {
        "id": pair["id"],
        "question": pair["question"],
        "passed": not failures,
        "failures": failures,
        "route": route,
        "expected_route": pair["expected_route"],
        "known_weakness": pair.get("known_weakness", ""),
        "recovery_count": state.get("recovery_count", 0),
        "sql_regenerations": state.get("sql_regenerations", 0),
        "citation_count": len(citations),
        "answer": state.get("answer", ""),
    }


def main() -> None:
    golden = json.loads(GOLDEN.read_text())
    pairs = golden["pairs"]

    results = []
    started = time.perf_counter()

    for index, pair in enumerate(pairs, start=1):
        print(f"[{index}/{len(pairs)}] {pair['id']}: {pair['question'][:50]}")
        try:
            state = ask(pair["question"])
        except Exception as error:  # noqa: BLE001 - one failure must not stop the run
            results.append(
                {
                    "id": pair["id"],
                    "question": pair["question"],
                    "passed": False,
                    "failures": [f"exception: {type(error).__name__}: {error}"],
                    "route": "ERROR",
                    "expected_route": pair["expected_route"],
                    "known_weakness": pair.get("known_weakness", ""),
                    "answer": "",
                }
            )
            continue
        results.append(check(pair, state))

    elapsed = time.perf_counter() - started

    core = [r for r in results if not r["known_weakness"]]
    weak = [r for r in results if r["known_weakness"]]

    routes_right = sum(1 for r in results if r["route"] == r["expected_route"])

    summary = {
        "total": len(results),
        "passed": sum(1 for r in results if r["passed"]),
        "core_total": len(core),
        "core_passed": sum(1 for r in core if r["passed"]),
        "known_weakness_total": len(weak),
        "known_weakness_passed": sum(1 for r in weak if r["passed"]),
        "route_accuracy": round(routes_right / len(results), 3),
        "elapsed_seconds": round(elapsed, 1),
    }

    RESULTS.mkdir(parents=True, exist_ok=True)
    output = RESULTS / "golden_run.json"
    output.write_text(
        json.dumps({"summary": summary, "results": results}, indent=2) + "\n"
    )

    print("\n" + "=" * 70)
    print(f"route accuracy      : {summary['route_accuracy']:.1%}")
    print(f"core pairs passed   : {summary['core_passed']}/{summary['core_total']}")
    print(
        f"known weaknesses    : {summary['known_weakness_passed']}/"
        f"{summary['known_weakness_total']} passed"
    )
    print(f"elapsed             : {summary['elapsed_seconds']}s")
    print(f"written to          : {output}")

    failed = [r for r in results if not r["passed"]]
    if failed:
        print("\nfailures:")
        for result in failed:
            marker = " (known weakness)" if result["known_weakness"] else ""
            print(f"  {result['id']}{marker}: {'; '.join(result['failures'])}")


if __name__ == "__main__":
    main()
