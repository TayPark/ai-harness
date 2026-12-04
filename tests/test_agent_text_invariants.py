"""Executable repository invariants replacing prose rules in CONTRIBUTING.md and AGENTS.md."""

from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SLOP_SCRIPT = ROOT / "skills" / "anti-slop" / "scripts" / "check_slop.py"
SPEC = importlib.util.spec_from_file_location("check_slop_inv", SLOP_SCRIPT)
assert SPEC and SPEC.loader
check_slop = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_slop)


def test_every_repo_script_has_unit_test_file() -> None:
    """Enforces CONTRIBUTING.md: every script under scripts/ or harness/scripts/ has unit tests."""
    test_names = {p.name for p in (ROOT / "tests").glob("test_*.py")}
    for folder in (ROOT / "scripts", ROOT / "harness" / "scripts"):
        for script in sorted(folder.glob("*.py")):
            expected = f"test_{script.stem.replace('-', '_')}.py"
            assert expected in test_names, f"missing unit test file tests/{expected} for {script.relative_to(ROOT)}"


def test_no_v2_duplicate_python_scripts() -> None:
    """Enforces AGENTS.md minimal-diff rule: no *_v2.py duplicate script files."""
    duplicates = [
        p.relative_to(ROOT).as_posix()
        for p in ROOT.rglob("*_v2.py")
        if not any(part in {".git", ".venv", ".work"} for part in p.parts)
    ]
    assert duplicates == [], f"found duplicate _v2 Python scripts: {duplicates}"


def test_root_and_harness_markdown_pass_anti_slop() -> None:
    """Enforces CONTRIBUTING.md prose quality gate across root and harness Markdown files."""
    targets = [ROOT / "AGENTS.md", ROOT / "CONTRIBUTING.md"]
    targets.extend(sorted((ROOT / "harness").rglob("*.md")))
    failures: list[str] = []
    for path in targets:
        result = check_slop.analyze_text(path.read_text(encoding="utf-8"))
        if not result["strict_pass"]:
            failures.append(f"{path.relative_to(ROOT)}: {result['findings']}")
    assert failures == [], "anti-slop failures:\n" + "\n".join(failures)
