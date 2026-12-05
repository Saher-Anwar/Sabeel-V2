"""The Test ID catalogue of 07-testing.md §4: the only list of ids a ``tid`` marker may name."""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
TESTING_DOC = REPO_ROOT / "docs" / "proposed" / "07-testing.md"

_ROW = re.compile(r"^\| (T-[A-Z]+-\d{2}) \|", re.MULTILINE)
TEST_ID = re.compile(r"^T-[A-Z]+-\d{2}$")


def known_test_ids(text: str | None = None) -> frozenset[str]:
    """Every id in a catalogue table row of 07 §4 (``| T-ARC-01 | U | ...``)."""
    return frozenset(_ROW.findall(TESTING_DOC.read_text() if text is None else text))
