#!/usr/bin/env python3
"""Fail-closed release workflow: verify gates, rebase/squash onto main, push, and sync hosts."""

from __future__ import annotations

import argparse
import runpy
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HARNESS = runpy.run_path(str(REPO_ROOT / "harness/scripts/harness.py"))
GAMING = runpy.run_path(str(REPO_ROOT / "scripts/check_test_gaming.py"))
# Pathspecs, not string checks on output: git quotes tabs, quotes, and non-ASCII in printed paths.
T2_PATHSPECS = ("harness/", *GAMING["PROTECTED_GATE_PREFIXES"], *sorted(GAMING["PROTECTED_GATE_FILES"]))
RISK_TIERS = ("T1", "T2", "T3")


def _python_exe(repo: Path) -> str:
    venv_py = HARNESS["repo_venv_python"](repo)
    if venv_py:
        return str(venv_py)

    fallback = None
    candidates = [sys.executable, "/opt/homebrew/bin/python3", "python3"]
    candidates.extend(f"python3.{minor}" for minor in range(15, 10, -1))
    for candidate in dict.fromkeys(candidates):
        py = shutil.which(candidate)
        if not py:
            continue
        try:
            probe = subprocess.run(
                [py, "-c", "import sys\nif sys.version_info < (3, 11): sys.exit(2)\nimport pytest"],
                capture_output=True, timeout=5,
            )
        except (OSError, subprocess.TimeoutExpired):
            continue
        if probe.returncode == 0:
            return py
        if probe.returncode == 1 and fallback is None:
            fallback = py
    return fallback or sys.executable


def _check_verdict(
    repo: Path, base: str, tier: str, path: Path | None, implementer_packet: Path | None = None,
) -> bool:
    if tier == "T1" and _git_out(repo, ["diff", "--name-only", "--no-renames", f"{base}...HEAD", "--", *T2_PATHSPECS]):
        tier = "T2"
        print("Effective risk tier raised to T2 for harness, gate, or release changes")
    if path is None:
        if tier == "T1":
            return True
        print(f"FAIL: {tier} requires --verdict-file", file=sys.stderr)
        return False
    try:
        valid, errors, verdict = HARNESS["validate_packet"](
            path, packet_type="ReviewVerdict", base_dir=repo, implementer_packet=implementer_packet,
        )
    except (OSError, ValueError, TypeError) as exc:
        print(f"FAIL: cannot validate ReviewVerdict: {exc}", file=sys.stderr)
        return False
    if not valid:
        print("FAIL: invalid ReviewVerdict: " + "; ".join(errors), file=sys.stderr)
        return False
    declared = verdict.get("risk_tier")
    if declared is not None and declared not in RISK_TIERS:
        print(f"FAIL: invalid risk_tier in ReviewVerdict: {declared!r}", file=sys.stderr)
        return False
    if declared is not None and declared > tier:
        tier = declared
        print(f"Effective risk tier raised to {tier} by the ReviewVerdict")
    revision = verdict["target_revision"].lower()
    if verdict["verdict"] != "PASS":
        print("FAIL: release requires a PASS verdict", file=sys.stderr)
    elif len(revision) < 7 or not _git_out(repo, ["rev-parse", "HEAD"]).startswith(revision):
        print("FAIL: target_revision must match HEAD (at least 7 characters)", file=sys.stderr)
    elif tier != "T1" and verdict.get("independent_verifier") is not True:
        print(f"FAIL: {tier} requires independent_verifier=true", file=sys.stderr)
    elif tier == "T3" and verdict.get("human_signoff") is not True:
        print("FAIL: T3 requires human_signoff=true", file=sys.stderr)
    else:
        return True
    return False


def _run(cmd: list[str], *, cwd: Path, check: bool = True, capture: bool = False) -> subprocess.CompletedProcess[str]:
    print(f"$ {' '.join(cmd)}", flush=True)
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        check=check,
        text=True,
        capture_output=capture,
    )


def _git_out(repo: Path, args: list[str]) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        text=True,
        capture_output=True,
    )
    return res.stdout.strip()


def _is_ancestor(repo: Path, ancestor: str, revision: str) -> bool:
    res = subprocess.run(
        ["git", "-C", str(repo), "merge-base", "--is-ancestor", ancestor, revision],
        check=False,
        capture_output=True,
    )
    return res.returncode == 0


def _changed_markdown_files(repo: Path, base: str) -> list[str]:
    files: set[str] = set()
    for diff_args in (
        ["-c", "core.quotePath=false", "diff", "--name-only", "--diff-filter=AMR", f"{base}...HEAD", "--", "*.md"],
        ["-c", "core.quotePath=false", "diff", "--name-only", "--diff-filter=AMR", "--", "*.md"],
        ["-c", "core.quotePath=false", "diff", "--cached", "--name-only", "--diff-filter=AMR", "--", "*.md"],
    ):
        res = subprocess.run(["git", "-C", str(repo), *diff_args], check=False, text=True, capture_output=True)
        if res.returncode == 0:
            files.update(line.strip() for line in res.stdout.splitlines() if line.strip())
    files.add("AGENTS.md")
    return sorted(f for f in files if (repo / f).is_file())


def run_verification_gates(repo: Path, base: str, *, allow_gate_edit: bool = False) -> None:
    py = _python_exe(repo)
    commands: list[list[str]] = [
        [py, "scripts/validate_public_package.py"],
        [py, "scripts/check_test_gaming.py", "--base", base, *(["--allow-gate-edit"] if allow_gate_edit else [])],
        [py, "scripts/eval_trajectory.py", "--fixture", "tests/fixtures/harness_golden_trajectories.json"],
    ]
    for md in _changed_markdown_files(repo, base):
        commands.append([py, "skills/anti-slop/scripts/check_slop.py", "--strict", "--file", md])
    commands.extend(
        [
            [
                py,
                "-m",
                "pytest",
                "-q",
                "tests",
                "skills/spec-driven-development/02-assessment/sdd-02-assess-implementation-spec/tests",
                "skills/spec-driven-development/05-release-readiness/sdd-05-assess-release-readiness/tests",
                "skills/anti-slop/tests",
            ],
            [py, "-m", "unittest", "discover", "-s", "skills/evaluate-with-rubric/tests", "-q"],
            ["git", "-C", str(repo), "diff", f"{base}...HEAD", "--check"],
        ]
    )
    for cmd in commands:
        _run(cmd, cwd=repo, check=True)


def default_squash_message(repo: Path, base: str, feature_branch: str) -> str:
    subjects = _git_out(repo, ["log", "--format=%s", f"{base}..HEAD"]).splitlines()
    if len(subjects) == 1 and subjects[0].strip():
        return subjects[0].strip()
    if subjects:
        bullets = "\n".join(f"- {s}" for s in subjects if s.strip())
        return f"chore: squash {feature_branch}\n\n{bullets}"
    return f"chore: squash {feature_branch}"


def build_execution_plan(
    *,
    strategy: str,
    remote: str,
    target_branch: str,
    base: str,
    feature_branch: str,
    squash_message: str | None,
    delete_branch: bool,
    skip_sync: bool,
    home: Path,
    py: str,
) -> list[list[str]]:
    plan: list[list[str]] = []
    if strategy == "rebase":
        plan.extend(
            [
                ["git", "checkout", target_branch],
                ["git", "merge", "--ff-only", base],
                ["git", "merge", "--ff-only", feature_branch],
            ]
        )
    else:
        msg = squash_message or f"chore: squash {feature_branch}"
        plan.extend(
            [
                ["git", "checkout", target_branch],
                ["git", "merge", "--ff-only", base],
                ["git", "merge", "--squash", feature_branch],
                ["git", "commit", "-m", msg],
            ]
        )
    # Push only the tree that passed the gates and the review.
    plan.append(["git", "diff", "--quiet", feature_branch, "HEAD"])
    plan.append(["git", "push", remote, target_branch])
    if delete_branch:
        flag = "-d" if strategy == "rebase" else "-D"
        plan.append(["git", "branch", flag, feature_branch])
    if not skip_sync:
        plan.extend(
            [
                [py, "harness/scripts/harness.py", "sync", "--home", str(home)],
                [py, "harness/scripts/harness.py", "doctor", "--home", str(home), "--check-runtime"],
            ]
        )
    return plan


def deploy_and_sync(
    repo: Path,
    *,
    strategy: str = "rebase",
    execute: bool = False,
    remote: str = "origin",
    target_branch: str = "main",
    base: str | None = None,
    message: str | None = None,
    allow_gate_edit: bool = False,
    delete_branch: bool = False,
    skip_sync: bool = False,
    skip_gates: bool = False,
    verify_only: bool = False,
    verdict_file: Path | None = None,
    risk_tier: str = "T1",
    implementer_packet: Path | None = None,
    home: Path | None = None,
) -> int:
    repo = repo.resolve()
    resolved_home = (home or Path.home()).expanduser().resolve()
    resolved_base = base or f"{remote}/{target_branch}"

    if verify_only:
        run_verification_gates(repo, resolved_base, allow_gate_edit=allow_gate_edit)
        print("PASS: all repository verification gates passed")
        return 0

    current_branch = _git_out(repo, ["rev-parse", "--abbrev-ref", "HEAD"])
    if current_branch in ("HEAD", target_branch, "master"):
        print(
            f"FAIL: run deploy-and-sync from a feature branch, not {current_branch!r}",
            file=sys.stderr,
        )
        return 1

    dirty = _git_out(repo, ["status", "--porcelain"])
    if dirty:
        print("FAIL: working tree is not clean; commit or stash changes first", file=sys.stderr)
        return 1

    _run(["git", "fetch", remote, target_branch], cwd=repo, check=True)

    ahead_count = int(_git_out(repo, ["rev-list", "--count", f"{resolved_base}..HEAD"]) or "0")
    if ahead_count == 0:
        print(f"FAIL: branch {current_branch!r} has 0 commits ahead of {resolved_base}", file=sys.stderr)
        return 1

    if not _is_ancestor(repo, resolved_base, "HEAD"):
        print(
            f"FAIL: {current_branch!r} does not contain {resolved_base}; rebase it, then rerun the gates and "
            "the review so that the verified commit is the one released",
            file=sys.stderr,
        )
        return 1
    if strategy == "rebase" and _git_out(repo, ["rev-list", "--merges", f"{resolved_base}..HEAD"]):
        print("FAIL: branch has merge commits; linearize it and review again, or use --strategy squash", file=sys.stderr)
        return 1

    if not _check_verdict(repo, resolved_base, risk_tier, verdict_file, implementer_packet):
        return 1
    if not skip_gates:
        run_verification_gates(repo, resolved_base, allow_gate_edit=allow_gate_edit)

    squash_msg = message if message else (default_squash_message(repo, resolved_base, current_branch) if strategy == "squash" else None)
    py = _python_exe(repo)
    plan = build_execution_plan(
        strategy=strategy,
        remote=remote,
        target_branch=target_branch,
        base=resolved_base,
        feature_branch=current_branch,
        squash_message=squash_msg,
        delete_branch=delete_branch,
        skip_sync=skip_sync,
        home=resolved_home,
        py=py,
    )

    if not execute:
        print("\n[dry-run] Verification passed. Re-run with --execute to run:")
        for step in plan:
            print(f"  {' '.join(step)}")
        return 0

    for step in plan:
        res = _run(step, cwd=repo, check=False)
        if res.returncode != 0:
            print(f"FAIL: command exited with {res.returncode}: {' '.join(step)}", file=sys.stderr)
            return res.returncode

    print(f"PASS: deployed {current_branch} -> {remote}/{target_branch} ({strategy}) and synced hosts")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verdict-file", type=Path, help="ReviewVerdict JSON for the current HEAD")
    parser.add_argument(
        "--implementer-packet", type=Path, help="Optional ReturnPacket JSON to cross-check reviewer independence.",
    )
    parser.add_argument(
        "--risk-tier",
        choices=RISK_TIERS,
        default=None,
        help="Risk tier of the change; required unless --verify-only. T2 and T3 need --verdict-file.",
    )
    parser.add_argument(
        "--strategy",
        choices=("rebase", "squash"),
        default="rebase",
        help="History integration strategy onto target branch (default: rebase).",
    )
    parser.add_argument(
        "--verify-only",
        action="store_true",
        help="Run all repository verification gates only (works on any branch or dirty worktree).",
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Actually merge, push, and sync hosts (default: dry-run after gates; a dry run still fetches the base).",
    )
    parser.add_argument("--remote", default="origin", help="Git remote name (default: origin).")
    parser.add_argument("--target-branch", default="main", help="Target release branch (default: main).")
    parser.add_argument("--base", default=None, help="Base ref for gates and rebase (default: <remote>/<target-branch>).")
    parser.add_argument("--message", "-m", default=None, help="Commit message for --strategy squash.")
    parser.add_argument(
        "--allow-gate-edit",
        action="store_true",
        help="Pass --allow-gate-edit to check_test_gaming.py for audited gate changes.",
    )
    parser.add_argument(
        "--delete-branch",
        action="store_true",
        help="Delete the feature branch after pushing target branch.",
    )
    parser.add_argument("--skip-sync", action="store_true", help="Skip harness.py sync and doctor.")
    parser.add_argument("--home", default=str(Path.home()), help="Target home directory for harness.py sync/doctor.")
    parser.add_argument("--repo", default=str(REPO_ROOT), help="Repository root path.")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.risk_tier is None and not args.verify_only:
        print("FAIL: --risk-tier is required for a release (T1, T2, or T3)", file=sys.stderr)
        return 1
    try:
        return deploy_and_sync(
            Path(args.repo),
            strategy=args.strategy,
            execute=args.execute,
            remote=args.remote,
            target_branch=args.target_branch,
            base=args.base,
            message=args.message,
            allow_gate_edit=args.allow_gate_edit,
            delete_branch=args.delete_branch,
            skip_sync=args.skip_sync,
            verify_only=args.verify_only,
            verdict_file=args.verdict_file,
            risk_tier=args.risk_tier or "T1",
            implementer_packet=args.implementer_packet,
            home=Path(args.home),
        )
    except subprocess.CalledProcessError as exc:
        print(f"FAIL: command failed with exit {exc.returncode}: {' '.join(exc.cmd)}", file=sys.stderr)
        return exc.returncode or 1


if __name__ == "__main__":
    raise SystemExit(main())
