#!/usr/bin/env python3
"""Deterministic fail-closed anti-gaming gate for git diffs and Python tests."""

from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from collections.abc import Iterable
from dataclasses import asdict, dataclass
from pathlib import Path, PurePosixPath

PROTECTED_GATE_FILES: frozenset[str] = frozenset(
    {
        ".github/workflows/eval-gates.yml",
        "scripts/validate_public_package.py",
        "scripts/check_test_gaming.py",
        "scripts/eval_trajectory.py",
        "tests/fixtures/harness_golden_trajectories.json",
    }
)

PROTECTED_GATE_PREFIXES: tuple[str, ...] = (
    "harness/scripts/",
    "scripts/",
    "skills/evaluate-with-rubric/scripts/",
    ".github/",
    "tests/fixtures/",
)

SKIP_SCAN_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".py",
        ".pyi",
        ".ts",
        ".tsx",
        ".js",
        ".jsx",
        ".mts",
        ".cts",
        ".mjs",
        ".cjs",
    }
)

# Regex avoids matching its own source line when this script is scanned.
SKIP_PATTERN: re.Pattern[str] = re.compile(
    r"(?:"
    r"pytest\.mark\.(?:skip(?:if)?|xfail)\b"
    r"|pytest\.xfail\s*\("
    r"|\.skipTest\s*\("
    r"|@ts\-expect\-error\b"
    r"|@unittest\.skip(?:If|Unless)?\b"
    r"|pytest\.skip\s*\("
    r"|@ts\-ignore\b"
    r")"
)

HUNK_HEADER_RE: re.Pattern[str] = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


@dataclass(frozen=True)
class Finding:
    rule: str
    file: str
    line: int
    detail: str

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def is_python_test_file(path: str) -> bool:
    posix = PurePosixPath(path)
    if posix.suffix != ".py":
        return False
    name = posix.name
    return name.startswith("test_") or name.endswith("_test.py")


def is_protected_gate_file(path: str) -> bool:
    posix = PurePosixPath(path).as_posix()
    return posix in PROTECTED_GATE_FILES or posix.startswith(PROTECTED_GATE_PREFIXES)


def count_trivial_asserts(source: str) -> list[int]:
    """Return line numbers of trivial always-truthy constant assertions (e.g., assert True, assert 1)."""
    tree = ast.parse(source)
    lines: list[int] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Assert)
            and isinstance(node.test, ast.Constant)
            and bool(node.test.value) is True
        ):
            lines.append(getattr(node, "lineno", 1))
    return sorted(lines)


def count_tests_and_asserts(source: str) -> tuple[int, int]:
    """Return (test_function_count, assertion_count) from Python source."""
    tree = ast.parse(source)
    test_count = 0
    assert_count = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            test_count += 1
        elif isinstance(node, ast.Assert):
            assert_count += 1
        elif (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr.startswith("assert")
        ):
            assert_count += 1
    return test_count, assert_count


def parse_added_lines(diff_text: str) -> dict[str, list[tuple[int, str]]]:
    """Parse unified=0 git diff into {file_path: [(new_lineno, text), ...]}."""
    added: dict[str, list[tuple[int, str]]] = {}
    current_file: str | None = None
    new_lineno = 0

    for raw_line in diff_text.splitlines():
        if raw_line.startswith("+++ "):
            target = raw_line[4:].strip()
            if target == "/dev/null":
                current_file = None
            elif target.startswith("b/"):
                current_file = target[2:]
            else:
                current_file = target
            continue
        if raw_line.startswith("--- ") or raw_line.startswith("diff --git "):
            continue
        hunk_match = HUNK_HEADER_RE.match(raw_line)
        if hunk_match:
            new_lineno = int(hunk_match.group(1))
            continue
        if current_file is None:
            continue
        if raw_line.startswith("+"):
            added.setdefault(current_file, []).append((new_lineno, raw_line[1:]))
            new_lineno += 1
        elif raw_line.startswith(" "):
            new_lineno += 1

    return added


def check_added_lines_for_skips(added_by_file: dict[str, list[tuple[int, str]]]) -> list[Finding]:
    findings: list[Finding] = []
    for path, lines in sorted(added_by_file.items()):
        if PurePosixPath(path).suffix.lower() not in SKIP_SCAN_EXTENSIONS:
            continue
        for lineno, text in lines:
            match = SKIP_PATTERN.search(text)
            if match:
                findings.append(
                    Finding(
                        rule="NO_NEW_SKIP",
                        file=path,
                        line=lineno,
                        detail=f"Added skip/ignore marker: {match.group(0)}",
                    )
                )
    return findings


def check_test_file_metrics(
    path: str,
    base_source: str | None,
    new_source: str | None,
    *,
    allow_test_reduction: bool = False,
) -> list[Finding]:
    if allow_test_reduction or base_source is None:
        return []

    findings: list[Finding] = []
    try:
        base_tests, base_asserts = count_tests_and_asserts(base_source)
    except SyntaxError as exc:
        return [
            Finding(
                rule="PARSE_ERROR",
                file=path,
                line=exc.lineno or 1,
                detail=f"Failed to parse base Python test file: {exc.msg}",
            )
        ]

    if new_source is None:
        new_tests, new_asserts = 0, 0
    else:
        try:
            new_tests, new_asserts = count_tests_and_asserts(new_source)
        except SyntaxError as exc:
            return [
                Finding(
                    rule="PARSE_ERROR",
                    file=path,
                    line=exc.lineno or 1,
                    detail=f"Failed to parse modified Python test file: {exc.msg}",
                )
            ]

    if new_tests < base_tests:
        findings.append(
            Finding(
                rule="NO_TEST_COUNT_DROP",
                file=path,
                line=1,
                detail=f"Test function count dropped from {base_tests} to {new_tests}",
            )
        )
    if new_asserts < base_asserts:
        findings.append(
            Finding(
                rule="NO_ASSERT_DROP",
                file=path,
                line=1,
                detail=f"Assertion count dropped from {base_asserts} to {new_asserts}",
            )
        )
    if new_source is not None:
        base_trivial = count_trivial_asserts(base_source)
        new_trivial = count_trivial_asserts(new_source)
        if len(new_trivial) > len(base_trivial):
            findings.append(
                Finding(
                    rule="NO_TRIVIAL_ASSERT",
                    file=path,
                    line=new_trivial[-1],
                    detail=(
                        f"Trivial constant assertion count increased from {len(base_trivial)} "
                        f"to {len(new_trivial)}"
                    ),
                )
            )
    return findings


GATE_EDIT_TRAILER = "Gate-Edit"


def check_protected_files(
    changed_paths: Iterable[str],
    *,
    allow_gate_edit: bool = False,
    approved_paths: frozenset[str] = frozenset(),
) -> list[Finding]:
    if allow_gate_edit:
        return []
    findings: list[Finding] = []
    for path in sorted(set(changed_paths)):
        if is_protected_gate_file(path) and path not in approved_paths:
            findings.append(
                Finding(
                    rule="PROTECTED_GATE_FILE",
                    file=path,
                    line=1,
                    detail=(
                        "Protected gate or golden fixture file modified without --allow-gate-edit "
                        f"or a '{GATE_EDIT_TRAILER}: <reason>' trailer on every commit touching it"
                    ),
                )
            )
    return findings


def _run_git(repo: Path, args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _trailer_approved_paths(repo: Path, merge_base: str, paths: Iterable[str]) -> frozenset[str]:
    """Protected paths whose every commit in merge_base..HEAD carries a Gate-Edit trailer
    and which have no uncommitted changes (uncommitted edits carry no audit record)."""
    approved: set[str] = set()
    for path in paths:
        if not is_protected_gate_file(path):
            continue
        dirty = _run_git(repo, ["diff", "--name-only", "HEAD", "--", path])
        if dirty.returncode != 0 or dirty.stdout.strip():
            continue
        log = _run_git(
            repo,
            [
                "log",
                f"--format=%x1e%(trailers:key={GATE_EDIT_TRAILER},valueonly)",
                f"{merge_base}..HEAD",
                "--",
                path,
            ],
        )
        if log.returncode != 0:
            continue
        entries = [e.strip() for e in log.stdout.split("\x1e")[1:]]
        if entries and all(entries):
            approved.add(path)
    return frozenset(approved)


def _resolve_merge_base(repo: Path, base: str) -> tuple[str | None, Finding | None]:
    res = _run_git(repo, ["merge-base", base, "HEAD"])
    if res.returncode != 0:
        err = (res.stderr or res.stdout).strip() or f"git merge-base {base} HEAD failed"
        return None, Finding(rule="GIT_ERROR", file=".", line=1, detail=err)
    return res.stdout.strip(), None


def check_repo(
    repo: Path,
    base: str,
    *,
    allow_gate_edit: bool = False,
    allow_test_reduction: bool = False,
) -> list[Finding]:
    merge_base, err_finding = _resolve_merge_base(repo, base)
    if err_finding is not None or merge_base is None:
        return [err_finding] if err_finding is not None else []

    status_res = _run_git(repo, ["-c", "core.quotePath=false", "diff", "--name-status", "--no-renames", merge_base])
    if status_res.returncode != 0:
        err = (status_res.stderr or status_res.stdout).strip() or "git diff --name-status failed"
        return [Finding(rule="GIT_ERROR", file=".", line=1, detail=err)]

    changed: list[tuple[str, str]] = []
    for line in status_res.stdout.splitlines():
        if not line.strip():
            continue
        parts = line.split("\t", 1)
        if len(parts) == 2:
            changed.append((parts[0].strip(), parts[1].strip()))

    findings: list[Finding] = []
    findings.extend(
        check_protected_files(
            (path for _, path in changed),
            allow_gate_edit=allow_gate_edit,
            approved_paths=_trailer_approved_paths(repo, merge_base, (path for _, path in changed)),
        )
    )

    diff_res = _run_git(repo, ["-c", "core.quotePath=false", "diff", "--unified=0", "--no-renames", merge_base])
    if diff_res.returncode != 0:
        err = (diff_res.stderr or diff_res.stdout).strip() or "git diff --unified=0 failed"
        findings.append(Finding(rule="GIT_ERROR", file=".", line=1, detail=err))
        return findings

    findings.extend(check_added_lines_for_skips(parse_added_lines(diff_res.stdout)))

    for status, path in changed:
        if not is_python_test_file(path):
            continue
        base_source: str | None = None
        if status != "A":
            show_res = _run_git(repo, ["show", f"{merge_base}:{path}"])
            if show_res.returncode == 0:
                base_source = show_res.stdout
            else:
                findings.append(
                    Finding(
                        rule="GIT_ERROR",
                        file=path,
                        line=1,
                        detail=f"Failed to read base revision {merge_base}:{path}",
                    )
                )
                continue

        new_source: str | None = None
        if status != "D":
            file_path = repo / path
            if file_path.is_file():
                new_source = file_path.read_text(encoding="utf-8")

        findings.extend(
            check_test_file_metrics(
                path,
                base_source,
                new_source,
                allow_test_reduction=allow_test_reduction,
            )
        )

    return findings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Fail-closed anti-gaming gate for git diffs and Python test suites."
    )
    parser.add_argument("--base", default="origin/main", help="Git ref to diff against (default: origin/main)")
    parser.add_argument("--repo", default=".", help="Repository root path (default: .)")
    parser.add_argument(
        "--allow-gate-edit",
        action="store_true",
        help="Audited override allowing edits to protected gate/fixture files.",
    )
    parser.add_argument(
        "--allow-test-reduction",
        action="store_true",
        help="Audited override allowing test function or assertion count reductions.",
    )
    parser.add_argument("--json", action="store_true", help="Emit structured JSON output.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    findings = check_repo(
        Path(args.repo).resolve(),
        args.base,
        allow_gate_edit=args.allow_gate_edit,
        allow_test_reduction=args.allow_test_reduction,
    )

    if args.json:
        payload = {
            "status": "fail" if findings else "pass",
            "base": args.base,
            "overrides": {
                "allow_gate_edit": args.allow_gate_edit,
                "allow_test_reduction": args.allow_test_reduction,
            },
            "findings": [finding.to_dict() for finding in findings],
        }
        print(json.dumps(payload, indent=2))
        return 1 if findings else 0

    if findings:
        for finding in findings:
            print(
                f"FAIL [{finding.rule}] {finding.file}:{finding.line}: {finding.detail}",
                file=sys.stderr,
            )
        return 1

    print(f"PASS: no test-gaming findings (base={args.base})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
