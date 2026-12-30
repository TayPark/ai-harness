"""Unit tests for scripts/deploy-and-sync.py."""

from __future__ import annotations

import importlib.util
import json
import subprocess
from pathlib import Path

import pytest

SCRIPT_PATH = Path(__file__).resolve().parents[1] / "scripts" / "deploy-and-sync.py"
SPEC = importlib.util.spec_from_file_location("deploy_and_sync", SCRIPT_PATH)
assert SPEC and SPEC.loader
deploy_mod = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(deploy_mod)


def _git(repo: Path, *args: str) -> str:
    res = subprocess.run(
        ["git", "-C", str(repo), *args],
        check=True,
        text=True,
        capture_output=True,
    )
    return res.stdout.strip()


def _init_repo_with_remote(tmp_path: Path) -> tuple[Path, Path]:
    bare = tmp_path / "remote.git"
    work = tmp_path / "work"
    bare.mkdir()
    _git(bare, "init", "--bare", "-b", "main")
    work.mkdir()
    _git(work, "init", "-b", "main")
    _git(work, "config", "user.name", "Test User")
    _git(work, "config", "user.email", "test@example.com")
    (work / "README.md").write_text("# test\n", encoding="utf-8")
    _git(work, "add", "README.md")
    _git(work, "commit", "-m", "init")
    _git(work, "remote", "add", "origin", str(bare))
    _git(work, "push", "-u", "origin", "main")
    return work, bare


def test_python_shared_worktree_and_local_precedence(tmp_path: Path) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    child = tmp_path / "child"
    _git(work, "worktree", "add", "-b", "feature", str(child))
    for root in (work, child):
        py = root / ".venv/bin/python"
        py.parent.mkdir(parents=True)
        py.touch()
        assert Path(deploy_mod._python_exe(child)).samefile(py)


def test_python_probe_prefers_modern_pytest(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(deploy_mod.sys, "executable", "old")
    codes = {"old": 2, "python3": 1, "python3.11": 0}
    monkeypatch.setattr(deploy_mod.shutil, "which", lambda name: name if name in codes else None)
    monkeypatch.setattr(subprocess, "run", lambda cmd, **kwargs: subprocess.CompletedProcess(cmd, codes[cmd[0]]))
    assert deploy_mod._python_exe(tmp_path) == "python3.11"
    del codes["python3.11"]
    assert deploy_mod._python_exe(tmp_path) == "python3"


@pytest.mark.parametrize("changed", ["harness/hooks", "scripts/deploy-and-sync.py"])
def test_release_verdict_binding(tmp_path: Path, capsys, monkeypatch, changed: str) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feat/hooks")
    (work / changed).parent.mkdir()
    (work / changed).write_text("test")
    _git(work, "add", changed)
    _git(work, "commit", "-m", "hooks")
    head = _git(work, "rev-parse", "HEAD")
    path = tmp_path / "review.json"
    verdict = {
        "schema_version": "1.0", "task_id": "test", "target_revision": head,
        "reviewer_model": "reviewer", "independent_verifier": True, "verdict": "PASS",
        "critical_findings": [], "non_blocking_notes": [], "checks_run": ["pytest"],
    }
    monkeypatch.setattr(deploy_mod, "run_verification_gates", lambda *args, **kwargs: None)
    assert deploy_mod._check_verdict(work, "main", "T1", None) is False
    assert deploy_mod.main(["--repo", str(work), "--verify-only"]) == 0
    assert deploy_mod.main(["--repo", str(work)]) == 1
    args = ["--repo", str(work), "--risk-tier", "T2"]
    assert deploy_mod.main(args) == 1
    args += ["--verdict-file", str(path)]
    assert deploy_mod.main(args) == 1
    for fields in ({"verdict": "FAIL"}, {"target_revision": head[:6]}, {"target_revision": "0"*40},
                   {"critical_findings": ["bug"]}, {"schema_version": "2.0"}):
        path.write_text(json.dumps({**verdict, **fields}))
        assert deploy_mod.main(args) == 1
    path.write_text(json.dumps(verdict))
    assert deploy_mod._check_verdict(work, "main", "T1", path) is True
    assert deploy_mod.main(args) == 0
    assert deploy_mod.deploy_and_sync(work, risk_tier="T1", verdict_file=path, skip_gates=True) == 0
    assert "raised to T2" in capsys.readouterr().out
    for signoff in (None, False, 1, "true", True):
        path.write_text(json.dumps({**verdict, "target_revision": head[:7], "human_signoff": signoff}))
        assert deploy_mod._check_verdict(work, "main", "T3", path) == (signoff is True)



@pytest.mark.parametrize(
    "changed",
    ["scripts/check_test_gaming.py", "skills/evaluate-with-rubric/scripts/compare_runs.py", "tests/fixtures/x.json",
     "scripts/게이트.py", "harness/훅.py"],
)
def test_protected_gate_paths_escalate_to_t2(tmp_path: Path, capsys, changed: str) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feat/gate")
    (work / changed).parent.mkdir(parents=True, exist_ok=True)
    (work / changed).write_text("test")
    _git(work, "add", changed)
    _git(work, "commit", "-m", "gate")
    assert deploy_mod._check_verdict(work, "main", "T1", None) is False
    assert "raised to T2" in capsys.readouterr().out


def test_unprotected_path_stays_t1(tmp_path: Path) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feat/docs")
    (work / "docs.md").write_text("x")
    _git(work, "add", "docs.md")
    _git(work, "commit", "-m", "docs")
    assert deploy_mod._check_verdict(work, "main", "T1", None) is True


@pytest.mark.parametrize(
    ("content", "expected"),
    [
        ({"validation_status": "VALID", "comparison_verdict": "STATISTICAL_WIN"}, 0),
        ({"validation_status": "VALID", "comparison_verdict": "NO_STATISTICAL_WIN"}, 0),
        ({"validation_status": "VALID", "comparison_verdict": "STATISTICAL_REGRESSION"}, 1),
        ({"validation_status": "VALID", "comparison_verdict": "FAIL_GATE"}, 1),
        ({"validation_status": "VALID", "comparison_verdict": "DESCRIPTIVE_ONLY"}, 1),
        ({"validation_status": "INVALID", "comparison_verdict": "INVALID"}, 1),
        ({"validation_status": "VALID", "comparison_verdict": "SOMETHING_NEW"}, 1),
        ({"validation_status": "INVALID", "comparison_verdict": "STATISTICAL_WIN"}, 1),
        (["STATISTICAL_WIN"], 1),
        ("{not json", 1),
        (None, 1),
    ],
)
def test_comparison_file_fail_closed(tmp_path: Path, capsys, monkeypatch, content, expected: int) -> None:
    monkeypatch.setattr(deploy_mod, "run_verification_gates", lambda *args, **kwargs: None)
    path = tmp_path / "comparison.json"
    if content is not None:
        path.write_text(content if isinstance(content, str) else json.dumps(content))
    rc = deploy_mod.main(["--repo", str(tmp_path), "--verify-only", "--comparison-file", str(path)])
    assert rc == expected
    if expected:
        assert "FAIL:" in capsys.readouterr().err


def test_rejects_main_branch(tmp_path: Path) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    rc = deploy_mod.deploy_and_sync(work, execute=False, skip_gates=True, skip_sync=True)
    assert rc == 1


def test_rejects_dirty_worktree(tmp_path: Path) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feat/demo")
    (work / "dirty.txt").write_text("uncommitted\n", encoding="utf-8")
    rc = deploy_mod.deploy_and_sync(work, execute=False, skip_gates=True, skip_sync=True)
    assert rc == 1


def test_dry_run_leaves_remote_unchanged(tmp_path: Path) -> None:
    work, bare = _init_repo_with_remote(tmp_path)
    before_remote = _git(bare, "rev-parse", "refs/heads/main")
    _git(work, "checkout", "-b", "feat/demo")
    (work / "a.txt").write_text("a\n", encoding="utf-8")
    _git(work, "add", "a.txt")
    _git(work, "commit", "-m", "feat: add a")

    rc = deploy_mod.deploy_and_sync(work, strategy="rebase", execute=False, skip_gates=True, skip_sync=True)
    assert rc == 0
    assert _git(bare, "rev-parse", "refs/heads/main") == before_remote
    assert _git(work, "rev-parse", "--abbrev-ref", "HEAD") == "feat/demo"


def test_execute_rebase_pushes_linear_history_and_deletes_branch(tmp_path: Path) -> None:
    work, bare = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feat/rebase-test")
    (work / "a.txt").write_text("a\n", encoding="utf-8")
    _git(work, "add", "a.txt")
    _git(work, "commit", "-m", "feat: commit 1")
    (work / "b.txt").write_text("b\n", encoding="utf-8")
    _git(work, "add", "b.txt")
    _git(work, "commit", "-m", "feat: commit 2")

    rc = deploy_mod.deploy_and_sync(
        work,
        strategy="rebase",
        execute=True,
        delete_branch=True,
        skip_gates=True,
        skip_sync=True,
    )
    assert rc == 0
    assert _git(work, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert _git(bare, "rev-parse", "refs/heads/main") == _git(work, "rev-parse", "HEAD")
    subjects = _git(work, "log", "--format=%s", "-n", "3").splitlines()
    assert subjects == ["feat: commit 2", "feat: commit 1", "init"]
    branches = _git(work, "branch", "--list", "feat/rebase-test")
    assert branches == ""


def test_execute_squash_creates_single_commit_and_pushes(tmp_path: Path) -> None:
    work, bare = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feat/squash-test")
    (work / "a.txt").write_text("a\n", encoding="utf-8")
    _git(work, "add", "a.txt")
    _git(work, "commit", "-m", "wip 1")
    (work / "b.txt").write_text("b\n", encoding="utf-8")
    _git(work, "add", "b.txt")
    _git(work, "commit", "-m", "wip 2")

    rc = deploy_mod.deploy_and_sync(
        work,
        strategy="squash",
        message="feat: squashed release",
        execute=True,
        delete_branch=True,
        skip_gates=True,
        skip_sync=True,
    )
    assert rc == 0
    assert _git(work, "rev-parse", "--abbrev-ref", "HEAD") == "main"
    assert _git(bare, "rev-parse", "refs/heads/main") == _git(work, "rev-parse", "HEAD")
    subjects = _git(work, "log", "--format=%s", "-n", "2").splitlines()
    assert subjects == ["feat: squashed release", "init"]
    assert _git(work, "branch", "--list", "feat/squash-test") == ""


def test_verify_only_runs_on_main_with_dirty_worktree(tmp_path: Path, monkeypatch) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    (work / "dirty.txt").write_text("uncommitted\n", encoding="utf-8")
    called: list[tuple[Path, str, bool]] = []

    def fake_gates(repo: Path, base: str, *, allow_gate_edit: bool = False) -> None:
        called.append((repo, base, allow_gate_edit))

    monkeypatch.setattr(deploy_mod, "run_verification_gates", fake_gates)
    rc = deploy_mod.deploy_and_sync(work, verify_only=True, allow_gate_edit=True)
    assert rc == 0
    assert called == [(work.resolve(), "origin/main", True)]


def test_changed_markdown_skips_files_deleted_in_worktree(tmp_path: Path) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feature")
    (work / "GONE.md").write_text("# gone\n", encoding="utf-8")
    (work / "KEEP.md").write_text("# keep\n", encoding="utf-8")
    _git(work, "add", "GONE.md", "KEEP.md")
    _git(work, "commit", "-m", "add docs")
    (work / "GONE.md").unlink()
    assert deploy_mod._changed_markdown_files(work, "origin/main") == ["KEEP.md"]


def test_changed_markdown_includes_renamed_files(tmp_path: Path) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    body = "".join(f"Line {i} of the guide.\n" for i in range(20))
    (work / "OLD.md").write_text(body, encoding="utf-8")
    _git(work, "add", "OLD.md")
    _git(work, "commit", "-m", "add guide")
    _git(work, "push", "origin", "main")
    _git(work, "checkout", "-b", "feature")
    _git(work, "mv", "OLD.md", "NEW.md")
    (work / "NEW.md").write_text(body + "One edited line.\n", encoding="utf-8")
    _git(work, "commit", "-am", "rename and edit guide")
    assert deploy_mod._changed_markdown_files(work, "origin/main") == ["NEW.md"]
