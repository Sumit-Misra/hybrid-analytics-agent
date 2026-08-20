"""Synthetic corpus content must declare itself as such.

The mixed-provenance corpus is only defensible if the synthetic half is
unmistakably labelled wherever it appears.
"""

from pathlib import Path

import pytest
import yaml

MANIFEST_PATH = Path("data/sources/manifest.yaml")
SYNTHETIC_DIR = Path("data/synthetic")

ENTRIES = yaml.safe_load(MANIFEST_PATH.read_text())["documents"]
SYNTHETIC = [e for e in ENTRIES if e.get("provenance") == "SYNTHETIC"]


def test_every_entry_declares_provenance():
    missing = [e["filename"] for e in ENTRIES if not e.get("provenance")]
    assert not missing, f"entries without provenance: {missing}"


def test_provenance_values_are_valid():
    allowed = {"PUBLIC", "SYNTHETIC"}
    bad = [e["filename"] for e in ENTRIES if e["provenance"] not in allowed]
    assert not bad, f"invalid provenance values: {bad}"


def test_synthetic_entries_have_no_source_url():
    """Authored content must not appear to come from an external source."""
    wrong = [e["filename"] for e in SYNTHETIC if e.get("source_url")]
    assert not wrong, f"synthetic entries claiming a source_url: {wrong}"


@pytest.mark.parametrize("entry", SYNTHETIC, ids=lambda e: e["filename"])
def test_synthetic_file_is_labelled_in_its_own_text(entry):
    path = SYNTHETIC_DIR / entry["filename"]
    assert path.exists(), f"{path} is missing"
    head = path.read_text()[:600].upper()
    assert "SYNTHETIC" in head, (
        f"{entry['filename']} must declare SYNTHETIC in its opening lines"
    )
