"""The reference table and the document corpus must agree.

If a seeded description drifts from what the source document says, the
SQL path and the RAG path start describing the same code differently and
the hybrid path reconciles two incompatible claims into one confident,
wrong answer.
"""

import json
from pathlib import Path

import pytest
from sqlalchemy import text

from hybrid_agent.db import get_engine

VERIFIED_PATH = Path("data/sources/upi_seed_descriptions.json")


@pytest.fixture(scope="module")
def verified() -> dict[str, dict[str, str]]:
    return json.loads(VERIFIED_PATH.read_text())["codes"]


@pytest.fixture(scope="module")
def seeded() -> dict[str, str]:
    with get_engine().connect() as conn:
        rows = conn.execute(
            text("SELECT code, short_description FROM response_codes WHERE rail = 'UPI'")
        ).all()
    return {code: description for code, description in rows}


def test_every_seeded_upi_code_is_verified(seeded, verified):
    unverified = set(seeded) - set(verified)
    assert not unverified, f"UPI codes with no verified source: {sorted(unverified)}"


def test_no_stale_verified_entries(seeded, verified):
    orphaned = set(verified) - set(seeded)
    assert not orphaned, f"verified but not seeded: {sorted(orphaned)}"


def test_descriptions_match_the_source_document(seeded, verified):
    for code, description in sorted(seeded.items()):
        expected = verified[code]["description"]
        assert description == expected, (
            f"UPI {code}: database says {description!r}, "
            f"verified source says {expected!r}"
        )


def test_u54_is_not_seeded(seeded):
    """U54 is a credential-block validation error, not a timeout.

    It was seeded incorrectly and replaced by U67 (Debit Timeout).
    """
    assert "U54" not in seeded
