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

# section -> (required keys, id prefix, expected count)
SECTIONS = {
    "loops": ({"id", "name", "mechanism", "evidence_refs"}, "L", 5),
    "heuristics": ({"id", "name", "approve_when", "block_when", "evidence_refs"}, "H", 6),
    "boundaries": ({"id", "class", "scope", "owner", "enforcement_paths", "policy_paths"}, "B", None),
}
OPTIONAL_EMPTY = {"policy_paths"}


def _entries(section: str) -> list[dict]:
    return REGISTRY[section]


def _json_ids(section: str) -> set[str]:
    return {e["id"] for e in _entries(section)}


def md_table_ids(text: str, prefix: str) -> set[str]:
    """IDs in the first column of Markdown table rows, e.g. `| H3 | ...`."""
    return set(re.findall(rf"^\|\s*({prefix}\d+)\s*\|", text, re.M))


def _all_refs() -> list[str]:
    refs = [r for s in ("loops", "heuristics") for e in _entries(s) for r in e["evidence_refs"]]
    return refs + [p for e in _entries("boundaries") for key in ("enforcement_paths", "policy_paths") for p in e[key]]


@pytest.mark.parametrize("section", SECTIONS)
def test_schema_and_unique_ids(section: str) -> None:
    keys, prefix, count = SECTIONS[section]
    entries = _entries(section)
    if count is not None:
        assert len(entries) == count
    ids = [e["id"] for e in entries]
    assert len(ids) == len(set(ids)), f"duplicate ids in {section}"
    for entry in entries:
        assert set(entry) == keys, entry["id"]
        assert re.fullmatch(rf"{prefix}\d+", entry["id"])
        for key in keys - {"id"}:
            value = entry[key]
            if isinstance(value, list):
                assert value or key in OPTIONAL_EMPTY, (entry["id"], key)
            else:
                assert str(value).strip(), (entry["id"], key)


def test_boundaries_cover_both_classes() -> None:
    classes = {e["class"] for e in _entries("boundaries")}
    assert classes == {"bounded_rsi", "hitl_locked"}
    for entry in _entries("boundaries"):
        if entry["class"] == "hitl_locked":
            assert entry["owner"] == "human", entry["id"]


def test_enforcement_paths_are_code_and_policy_paths_are_prose() -> None:
    for entry in _entries("boundaries"):
        prose = [p for p in entry["enforcement_paths"] if p.endswith(".md")]
        assert not prose, f"{entry['id']}: prose listed as enforcement: {prose}"
        code = [p for p in entry["policy_paths"] if not p.endswith(".md")]
        assert not code, f"{entry['id']}: non-prose listed as policy: {code}"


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


@pytest.mark.parametrize("section", SECTIONS)
def test_markdown_table_ids_match_json_exactly(section: str) -> None:
    prefix = SECTIONS[section][1]
    md_ids, json_ids = md_table_ids(DOC, prefix), _json_ids(section)
    assert md_ids == json_ids, f"md-only {sorted(md_ids - json_ids)}, json-only {sorted(json_ids - md_ids)}"


def test_parser_detects_deleted_row_despite_range_mentions() -> None:
    row = next(line for line in DOC.splitlines() if line.startswith("| H3 |"))
    mutated = DOC.replace(row + "\n", "")
    assert "H1-H6" in mutated
    assert md_table_ids(mutated, "H") == _json_ids("heuristics") - {"H3"}


def test_parser_detects_markdown_only_row() -> None:
    mutated = DOC + "\n| H7 | extra | a | b | c |\n"
    assert md_table_ids(mutated, "H") - _json_ids("heuristics") == {"H7"}
