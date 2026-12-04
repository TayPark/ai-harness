"""Docs-vs-code checks for sdlc-stage-rubrics: stage table and profile dimension IDs."""

import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "sdlc-stage-rubrics"
_spec = importlib.util.spec_from_file_location("evaluate_sdlc_gate", SKILL / "scripts" / "evaluate_sdlc_gate.py")
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)

DIM_ID = re.compile(r"\b([RIVO][1-7])\b")


def _dimension_ids() -> set[str]:
    slugs = set(re.findall(r'"id":\s*"([riov][1-7])_', (SKILL / "rubrics" / "sdlc-stages.json").read_text(encoding="utf-8")))
    return {s.upper() for s in slugs}


def test_stage_table_critical_dimensions_match_gate() -> None:
    rows = [
        [c.strip() for c in line.strip().strip("|").split("|")]
        for line in (SKILL / "SKILL.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("| **")
    ]
    assert len(rows) == 4
    for cells in rows:
        stage = cells[0].strip("*").lower()
        documented = {i.lower() for i in DIM_ID.findall(cells[2])}
        actual = {s.split("_")[0] for s in gate.CRITICAL_DIMENSIONS[stage]}
        assert documented == actual, stage


def test_profile_dimension_ids_exist() -> None:
    known = _dimension_ids()
    assert len(known) == 28
    for profile in (SKILL / "references").glob("*-profile.md"):
        ids = set(DIM_ID.findall(profile.read_text(encoding="utf-8")))
        assert ids <= known, (profile.name, ids - known)
