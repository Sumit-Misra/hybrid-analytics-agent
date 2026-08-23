"""The streaming endpoint.

Asserts on event structure and ordering, not on content: which stages run
depends on the route the classifier picks and whether a query needs
regenerating, both of which vary between runs.
"""

import json

import pytest
from fastapi.testclient import TestClient

from hybrid_agent.api.main import app

client = TestClient(app)


def parse_events(body: str) -> list[tuple[str, dict]]:
    events = []
    for block in body.split("\n\n"):
        if not block.strip():
            continue
        name = data = None
        for line in block.splitlines():
            if line.startswith("event: "):
                name = line.removeprefix("event: ")
            elif line.startswith("data: "):
                data = json.loads(line.removeprefix("data: "))
        if name:
            events.append((name, data or {}))
    return events


class TestContract:
    def test_rejects_a_question_that_is_too_short(self):
        assert client.post("/ask/stream", json={"question": "hi"}).status_code == 422

    def test_returns_an_event_stream(self):
        with client.stream(
            "POST", "/ask/stream", json={"question": "What is the capital of France?"}
        ) as response:
            assert response.status_code == 200
            assert "text/event-stream" in response.headers["content-type"]


@pytest.mark.llm
class TestStreamedRun:
    def test_events_arrive_in_order_and_finish_with_done(self):
        response = client.post(
            "/ask/stream",
            json={"question": "What does UPI response code U30 mean?"},
        )
        events = parse_events(response.text)
        names = [name for name, _ in events]

        assert names[0] == "start"
        assert names[-1] == "done"
        assert "stage" in names

    def test_stage_events_are_numbered_and_timed(self):
        response = client.post(
            "/ask/stream",
            json={"question": "What was the failure rate by rail last month?"},
        )
        stages = [data for name, data in parse_events(response.text) if name == "stage"]

        assert stages
        assert [s["index"] for s in stages] == list(range(1, len(stages) + 1))
        # Timings must increase: they drive the UI's stage reveal.
        assert stages == sorted(stages, key=lambda s: s["elapsed_ms"])

    def test_done_payload_matches_the_ask_contract(self):
        """Both endpoints must return the same body shape."""
        question = "What does UPI response code Z9 mean?"

        streamed = [
            data
            for name, data in parse_events(
                client.post("/ask/stream", json={"question": question}).text
            )
            if name == "done"
        ][0]
        plain = client.post("/ask", json={"question": question}).json()

        assert set(streamed) == set(plain)
        assert streamed["route"] == plain["route"]

    def test_hybrid_question_streams_multiple_stages(self):
        response = client.post(
            "/ask/stream",
            json={
                "question": "Which failure code spiked most last month "
                "and what causes it?",
                "include_rows": False,
            },
        )
        events = parse_events(response.text)
        stages = [data for name, data in events if name == "stage"]
        done = [data for name, data in events if name == "done"][0]

        assert done["route"] == "HYBRID"
        assert len(stages) >= 4
        nodes = [s["node"] for s in stages]
        assert "hybrid_sql" in nodes
        assert "hybrid_rag" in nodes
        assert nodes[-1] == "compose"
