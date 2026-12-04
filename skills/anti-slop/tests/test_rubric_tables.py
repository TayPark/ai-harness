"""Structural contract for the format rubrics: header columns and BLOCKING severity."""
from pathlib import Path

import pytest

REFS = Path(__file__).resolve().parents[1] / "references"
HEADER = ["Pattern", "Severity", "`pass_boundary`", "`fail_boundary`", "`edge_cases`"]


@pytest.mark.parametrize("name", ["resume", "portfolio", "cover-letter"])
def test_rubric_table(name: str) -> None:
    rows = [
        [c.strip() for c in line.strip().strip("|").split("|")]
        for line in (REFS / f"{name}-rubric.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("|")
    ]
    assert rows[0] == HEADER
    body = rows[2:]
    assert body
    assert all(len(r) == len(HEADER) and r[1] == "`BLOCKING`" for r in body)
