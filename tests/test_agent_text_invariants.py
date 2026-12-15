"""Executable repository invariants that replace prose rules formerly kept in AGENTS.md and CONTRIBUTING.md."""

from __future__ import annotations

import importlib.util
import json
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SLOP_SCRIPT = ROOT / "skills" / "anti-slop" / "scripts" / "check_slop.py"
SPEC = importlib.util.spec_from_file_location("check_slop_inv", SLOP_SCRIPT)
assert SPEC and SPEC.loader
check_slop = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_slop)


def _migration_section() -> str:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    assert "### Migration" in readme, "README.md must keep a '### Migration' section"
    return re.split(r"\n#{2,3} ", readme.split("### Migration", 1)[1], maxsplit=1)[0]


def _migrated_names() -> set[str]:
    names: set[str] = set()
    for line in _migration_section().splitlines():
        if line.startswith("| `"):
            names.update(re.findall(r"`([a-z0-9-]+)`", line.split("|")[1]))
    return names


def _skill_dir_names() -> set[str]:
    return {p.parent.name for p in (ROOT / "skills").rglob("SKILL.md")}


def _git_lines(*args: str) -> list[str]:
    res = subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=False)
    return [line.strip() for line in res.stdout.splitlines() if line.strip()] if res.returncode == 0 else []


def test_every_repo_script_has_unit_test_file() -> None:
    """Every script under scripts/ or harness/scripts/ has a unit test file."""
    test_names = {p.name for p in (ROOT / "tests").glob("test_*.py")}
    for folder in (ROOT / "scripts", ROOT / "harness" / "scripts"):
        for script in sorted(folder.glob("*.py")):
            expected = f"test_{script.stem.replace('-', '_')}.py"
            assert expected in test_names, f"missing unit test file tests/{expected} for {script.relative_to(ROOT)}"


def test_no_v2_duplicate_python_scripts() -> None:
    """Minimal-diff rule: no *_v2.py duplicate script files."""
    duplicates = [
        p.relative_to(ROOT).as_posix()
        for p in ROOT.rglob("*_v2.py")
        if not any(part in {".git", ".venv", ".work"} for part in p.parts)
    ]
    assert duplicates == [], f"found duplicate _v2 Python scripts: {duplicates}"


def test_root_and_harness_markdown_pass_anti_slop() -> None:
    """Prose quality gate across root and harness Markdown files."""
    targets = [ROOT / "AGENTS.md", *sorted((ROOT / "harness").rglob("*.md"))]
    failures: list[str] = []
    for path in targets:
        result = check_slop.analyze_text(path.read_text(encoding="utf-8"))
        if not result["strict_pass"]:
            failures.append(f"{path.relative_to(ROOT)}: {result['findings']}")
    assert failures == [], "anti-slop failures:\n" + "\n".join(failures)


def test_renamed_skills_have_migration_rows() -> None:
    """A skill name that existed at HEAD or in history must still exist, be upstream-linked, or have a README Migration row."""
    seen = {Path(p).parent.name for p in _git_lines("log", "--diff-filter=D", "--name-only", "--format=", "--", "*SKILL.md")}
    seen |= {Path(p).parent.name for p in _git_lines("ls-tree", "-r", "--name-only", "HEAD") if p.endswith("/SKILL.md")}
    lock = json.loads((ROOT / "harness" / "upstream-skills.lock.json").read_text(encoding="utf-8"))
    upstream = {entry["name"] for entry in lock["skills"]}
    missing = sorted(seen - _skill_dir_names() - upstream - _migrated_names())
    assert missing == [], f"skills removed or renamed without a README Migration row: {missing}"


def test_migrated_names_are_not_kept_as_aliases_or_stale_references() -> None:
    """Old names in the Migration table are neither skill folders, symlinks, nor mentioned outside that table."""
    old = _migrated_names()
    aliases = sorted(
        p.relative_to(ROOT).as_posix() for p in (ROOT / "skills").rglob("*") if p.name in old and (p.is_dir() or p.is_symlink())
    )
    assert aliases == [], f"compatibility aliases for migrated skill names: {aliases}"
    readme = (ROOT / "README.md").read_text(encoding="utf-8").replace(_migration_section(), "")
    texts = {ROOT / "README.md": readme}
    for path in [ROOT / "AGENTS.md", *(ROOT / "skills").rglob("*.md"), *(ROOT / "harness").rglob("*.md")]:
        texts.setdefault(path, path.read_text(encoding="utf-8"))
    stale = sorted(
        f"{path.relative_to(ROOT)}: {name}"
        for path, text in texts.items()
        for name in old
        if re.search(rf"(?<![\w-]){re.escape(name)}(?![\w-])", text)
    )
    assert stale == [], f"stale references to migrated skill names: {stale}"


def test_skill_reference_docs_are_linked_from_skill() -> None:
    """Every file in a skill's references/ folder is named in that skill's SKILL.md, so no reference doc is orphaned."""
    orphans = sorted(
        ref.relative_to(ROOT).as_posix()
        for ref in (ROOT / "skills").rglob("references/*")
        if (ref.parent.parent / "SKILL.md").is_file() and f"references/{ref.name}" not in (ref.parent.parent / "SKILL.md").read_text(encoding="utf-8")
    )
    assert orphans == [], f"reference docs not named in their SKILL.md: {orphans}"


SECRET_RE = re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----|\bAKIA[0-9A-Z]{16}\b|\bsk-ant-[A-Za-z0-9_-]{20,}|\bghp_[A-Za-z0-9]{36}\b")


def test_no_tracked_env_files_or_credentials() -> None:
    """Tracked files carry no .env files, private keys, or common API token formats (mark test fakes with `pragma: allowlist secret`)."""
    tracked = _git_lines("ls-files")
    env_files = [p for p in tracked if Path(p).name.startswith(".env") and Path(p).name != ".env.example"]
    leaks = []
    for rel in tracked:
        path = ROOT / rel
        if path.is_file() and not path.is_symlink() and path.suffix not in {".jpg", ".png"}:
            text = path.read_text(encoding="utf-8", errors="ignore")
            if any(SECRET_RE.search(line) and "pragma: allowlist secret" not in line for line in text.splitlines()):
                leaks.append(rel)
    assert env_files == [] and leaks == [], f"env files: {env_files}; credential patterns: {leaks}"
