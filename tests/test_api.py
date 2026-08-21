"""API behaviour.

Most of these patch the graph out. Validation, error mapping, request-id
propagation and response shaping are all testable without spending money
or waiting twenty seconds, and they run in the default suite.

The two marked llm drive the real graph, to confirm the wiring.
"""

from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from hybrid_agent.api.main import app
from hybrid_agent.graph.state import DecisionStep, Route

client = TestClient(app)

FAKE_STATE = {
    "question": "test",
    "route": Route.SQL,
    "answer": "A test answer.",
    "answer_caveats": ["a caveat"],
    "sql_query": "SELECT 1",
    "sql_columns": ["n"],
    "sql_rows": [(1,)],
    "sql_row_count": 1,
    "sql_error": "",
    "rag_citations": [],
    "recovery_count": 0,
    "sql_regenerations": 0,
    "trail": [DecisionStep(node="classify", detail="picked SQL")],
}


class TestValidation:
    def test_rejects_a_question_that_is_too_short(self):
        assert client.post("/ask", json={"question": "hi"}).status_code == 422

    def test_rejects_a_missing_question(self):
        assert client.post("/ask", json={}).status_code == 422

    def test_rejects_an_oversized_question(self):
        response = client.post("/ask", json={"question": "x" * 1001})
        assert response.status_code == 422


class TestResponseShape:
    def test_returns_the_answer_with_its_evidence(self):
        with patch("hybrid_agent.api.main.ask", return_value=FAKE_STATE):
            body = client.post("/ask", json={"question": "a test question"}).json()

        assert body["answer"] == "A test answer."
        assert body["route"] == "SQL"
        assert body["caveats"] == ["a caveat"]
        assert body["sql"]["query"] == "SELECT 1"
        assert body["trail"][0]["node"] == "classify"
        assert body["elapsed_ms"] >= 0

    def test_trail_can_be_suppressed(self):
        with patch("hybrid_agent.api.main.ask", return_value=FAKE_STATE):
            body = client.post(
                "/ask", json={"question": "a test question", "include_trail": False}
            ).json()
        assert body["trail"] == []

    def test_rows_can_be_suppressed_while_keeping_the_query(self):
        """A consumer may want the SQL for review without the payload."""
        with patch("hybrid_agent.api.main.ask", return_value=FAKE_STATE):
            body = client.post(
                "/ask", json={"question": "a test question", "include_rows": False}
            ).json()
        assert body["sql"]["rows"] == []
        assert body["sql"]["query"] == "SELECT 1"
        assert body["sql"]["row_count"] == 1


class TestRequestId:
    def test_uses_the_supplied_id(self):
        with patch("hybrid_agent.api.main.ask", return_value=FAKE_STATE):
            response = client.post(
                "/ask",
                json={"question": "a test question"},
                headers={"x-request-id": "abc-123"},
            )
        assert response.json()["request_id"] == "abc-123"
        assert response.headers["x-request-id"] == "abc-123"

    def test_generates_one_when_absent(self):
        with patch("hybrid_agent.api.main.ask", return_value=FAKE_STATE):
            response = client.post("/ask", json={"question": "a test question"})
        assert response.json()["request_id"]


class TestErrorHandling:
    def test_graph_failure_returns_500_without_leaking_internals(self):
        with patch("hybrid_agent.api.main.ask", side_effect=RuntimeError("boom")):
            response = client.post("/ask", json={"question": "a test question"})
        assert response.status_code == 500
        assert "boom" not in response.text

    def test_an_unanswerable_question_is_a_200_not_an_error(self):
        """Refusing to answer is a successful outcome of a working system.

        Returning 4xx would make a correct refusal indistinguishable from
        a broken service.
        """
        refusal = {
            **FAKE_STATE,
            "route": Route.UNSUPPORTED,
            "answer": "I can only answer questions about payments.",
            "sql_query": "",
        }
        with patch("hybrid_agent.api.main.ask", return_value=refusal):
            response = client.post("/ask", json={"question": "what is the capital?"})
        assert response.status_code == 200
        assert response.json()["route"] == "UNSUPPORTED"


class TestHealth:
    def test_reports_corpus_and_data_counts(self):
        body = client.get("/health").json()
        assert body["status"] == "ok"
        assert body["transactions"] > 0
        assert body["embedded_chunks"] == body["doc_chunks"]


@pytest.mark.llm
class TestRealGraph:
    def test_a_real_question_returns_a_grounded_answer(self):
        body = client.post(
            "/ask", json={"question": "What does UPI response code U30 mean?"}
        ).json()
        assert body["route"] == "RAG"
        assert body["citations"]
        assert body["citations"][0]["provenance"] in ("PUBLIC", "SYNTHETIC")

    def test_a_quantitative_question_returns_sql_and_rows(self):
        body = client.post(
            "/ask", json={"question": "What was the failure rate by rail last month?"}
        ).json()
        assert body["route"] == "SQL"
        assert body["sql"]["row_count"] > 0
