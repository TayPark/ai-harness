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
    path.write_text(json.dumps({**verdict, "independent_verifier": False}))
    assert deploy_mod.main(args) == 1
    path.write_text(json.dumps({**verdict, "risk_tier": "T3"}))
    assert deploy_mod.main(args) == 1
    path.write_text(json.dumps({**verdict, "risk_tier": "high"}))
    assert deploy_mod.main(args) == 1
    path.write_text(json.dumps(verdict))
    assert deploy_mod._check_verdict(work, "main", "T1", path) is True
    assert deploy_mod.main(args) == 0
    assert deploy_mod.deploy_and_sync(work, risk_tier="T1", verdict_file=path, skip_gates=True) == 0
    assert "raised to T2" in capsys.readouterr().out
    for signoff in (None, False, 1, "true", True):
        path.write_text(json.dumps({**verdict, "target_revision": head[:7], "human_signoff": signoff}))
        assert deploy_mod._check_verdict(work, "main", "T3", path) == (signoff is True)


def test_rejects_main_branch(tmp_path: Path, capsys) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    # Stay ahead of origin so the "0 commits ahead" check cannot mask a missing branch check.
    _git(work, "commit", "--allow-empty", "-m", "ahead")
    rc = deploy_mod.deploy_and_sync(work, execute=False, skip_gates=True, skip_sync=True)
    assert rc == 1
    assert "from a feature branch, not 'main'" in capsys.readouterr().err


def test_rejects_dirty_worktree(tmp_path: Path, capsys) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feat/demo")
    # Stay ahead of origin so the "0 commits ahead" check cannot mask a missing dirty check.
    _git(work, "commit", "--allow-empty", "-m", "ahead")
    (work / "dirty.txt").write_text("uncommitted\n", encoding="utf-8")
    rc = deploy_mod.deploy_and_sync(work, execute=False, skip_gates=True, skip_sync=True)
    assert rc == 1
    assert "working tree is not clean" in capsys.readouterr().err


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


@pytest.mark.parametrize(
    "changed",
    ["scripts/check_test_gaming.py", ".github/workflows/eval-gates.yml", "tests/fixtures/x.json",
     "skills/evaluate-with-rubric/scripts/compare_runs.py", "scripts/게이트.py", "harness/훅.py",
     "harness/a\tb.py", 'harness/q"x.py'],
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


def test_renaming_a_file_out_of_a_protected_path_escalates(tmp_path: Path) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    (work / "scripts").mkdir()
    (work / "scripts" / "gate.py").write_text("x = 1\n" * 20)
    _git(work, "add", ".")
    _git(work, "commit", "-m", "gate")
    _git(work, "checkout", "-b", "feat/move")
    _git(work, "mv", "scripts/gate.py", "gate.py")
    _git(work, "commit", "-m", "move")
    assert deploy_mod._check_verdict(work, "main", "T1", None) is False


def test_unprotected_path_stays_t1(tmp_path: Path) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feat/docs")
    (work / "docs.md").write_text("x")
    _git(work, "add", "docs.md")
    _git(work, "commit", "-m", "docs")
    assert deploy_mod._check_verdict(work, "main", "T1", None) is True


def test_release_requires_explicit_risk_tier(tmp_path: Path, capsys, monkeypatch) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feat/docs")
    (work / "a.txt").write_text("a\n", encoding="utf-8")
    _git(work, "add", "a.txt")
    _git(work, "commit", "-m", "docs")
    monkeypatch.setattr(deploy_mod, "run_verification_gates", lambda *args, **kwargs: None)
    assert deploy_mod.main(["--repo", str(work)]) == 1
    assert "--risk-tier is required" in capsys.readouterr().err
    assert deploy_mod.main(["--repo", str(work), "--risk-tier", "T1"]) == 0


@pytest.mark.parametrize("strategy", ["rebase", "squash"])
def test_rejects_branch_behind_target(tmp_path: Path, capsys, strategy: str) -> None:
    work, bare = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feat/behind")
    (work / "a.txt").write_text("a\n", encoding="utf-8")
    _git(work, "add", "a.txt")
    _git(work, "commit", "-m", "feat")
    _git(work, "checkout", "main")
    (work / "b.txt").write_text("b\n", encoding="utf-8")
    _git(work, "add", "b.txt")
    _git(work, "commit", "-m", "main moves")
    _git(work, "push", "origin", "main")
    _git(work, "checkout", "feat/behind")
    before = _git(bare, "rev-parse", "main")
    assert deploy_mod.deploy_and_sync(work, strategy=strategy, execute=True, skip_gates=True, skip_sync=True) == 1
    assert "does not contain origin/main" in capsys.readouterr().err
    assert _git(bare, "rev-parse", "main") == before


def test_rebase_strategy_rejects_merge_commits(tmp_path: Path, capsys) -> None:
    work, _ = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "side")
    (work / "a.txt").write_text("a\n", encoding="utf-8")
    _git(work, "add", "a.txt")
    _git(work, "commit", "-m", "side")
    _git(work, "checkout", "-b", "feat/merge", "main")
    _git(work, "merge", "--no-ff", "-m", "merge side", "side")
    assert deploy_mod.deploy_and_sync(work, skip_gates=True, skip_sync=True) == 1
    assert "merge commits" in capsys.readouterr().err
    assert deploy_mod.deploy_and_sync(work, strategy="squash", skip_gates=True, skip_sync=True) == 0


def test_squash_does_not_push_unreviewed_local_main_commits(tmp_path: Path) -> None:
    work, bare = _init_repo_with_remote(tmp_path)
    _git(work, "checkout", "-b", "feat/squash")
    (work / "a.txt").write_text("a\n", encoding="utf-8")
    _git(work, "add", "a.txt")
    _git(work, "commit", "-m", "feat")
    _git(work, "checkout", "main")
    (work / "local.txt").write_text("unreviewed\n", encoding="utf-8")
    _git(work, "add", "local.txt")
    _git(work, "commit", "-m", "local only")
    _git(work, "checkout", "feat/squash")
    before = _git(bare, "rev-parse", "main")
    assert deploy_mod.deploy_and_sync(work, strategy="squash", execute=True, skip_gates=True, skip_sync=True) != 0
    assert _git(bare, "rev-parse", "main") == before
