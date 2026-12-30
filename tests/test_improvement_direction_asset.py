"""Drift checks for the improvement-direction registry and its Markdown companion."""

from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = json.loads((ROOT / "docs" / "improvement-direction.json").read_text(encoding="utf-8"))
DOC = (ROOT / REGISTRY["document"]).read_text(encoding="utf-8")
SHA_RE = re.compile(r"^[0-9a-f]{7,40}$")

SECTIONS = {
    "loops": ({"id", "name", "mechanism", "evidence_refs"}, r"L\d+", 5),
    "heuristics": ({"id", "name", "approve_when", "block_when", "evidence_refs"}, r"H\d+", 6),
    "boundaries": ({"id", "class", "scope", "owner", "enforcement_paths"}, r"B\d+", None),
}


def _entries(section: str) -> list[dict]:
    return REGISTRY[section]


def _all_refs() -> list[str]:
    refs = [r for s in ("loops", "heuristics") for e in _entries(s) for r in e["evidence_refs"]]
    return refs + [p for e in _entries("boundaries") for p in e["enforcement_paths"]]


@pytest.mark.parametrize("section", SECTIONS)
def test_schema_and_unique_ids(section: str) -> None:
    keys, id_pattern, count = SECTIONS[section]
    entries = _entries(section)
    if count is not None:
        assert len(entries) == count
    ids = [e["id"] for e in entries]
    assert len(ids) == len(set(ids)), f"duplicate ids in {section}"
    for entry in entries:
        assert set(entry) == keys, entry["id"]
        assert re.fullmatch(id_pattern, entry["id"])
        for key in keys - {"id"}:
            value = entry[key]
            assert value if isinstance(value, list) else str(value).strip(), (entry["id"], key)


def test_boundaries_cover_both_classes() -> None:
    classes = {e["class"] for e in _entries("boundaries")}
    assert classes == {"bounded_rsi", "hitl_locked"}
    for entry in _entries("boundaries"):
        if entry["class"] == "hitl_locked":
            assert entry["owner"] == "human", entry["id"]


def test_referenced_paths_exist() -> None:
    missing = [r for r in _all_refs() if not SHA_RE.match(r) and not (ROOT / r).exists()]
    assert not missing, f"missing repo paths: {missing}"


def test_referenced_commits_exist() -> None:
    # CI checks out with fetch-depth: 0, so every cited commit must resolve.
    missing = [
        r for r in _all_refs() if SHA_RE.match(r) and subprocess.run(
            ["git", "-C", str(ROOT), "cat-file", "-e", f"{r}^{{commit}}"], capture_output=True, check=False,
        ).returncode != 0
    ]
    assert not missing, f"unknown commits: {missing}"


def test_markdown_references_every_id() -> None:
    ids = [e["id"] for s in SECTIONS for e in _entries(s)]
    missing = [i for i in ids if not re.search(rf"\b{i}\b", DOC)]
    assert not missing, f"{REGISTRY['document']} does not mention {missing}"
