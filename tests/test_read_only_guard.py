"""Tests for mechanical read-only collection guard and project/env overrides."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HARNESS_SCRIPT = REPO_ROOT / "harness" / "scripts" / "harness.py"

spec = importlib.util.spec_from_file_location("harness_ro_test", HARNESS_SCRIPT)
assert spec is not None and spec.loader is not None
harness = importlib.util.module_from_spec(spec)
sys.modules["harness_ro_test"] = harness
spec.loader.exec_module(harness)


def test_inactive_read_only_allows_normal_tools(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("AI_HARNESS_READ_ONLY", raising=False)
    monkeypatch.delenv("AI_HARNESS_RO_OVERRIDE", raising=False)
    ev_write = {"toolCall": {"name": "write_file", "args": {"Path": str(tmp_path / "a.md")}}}
    assert harness.evaluate_pre_tool_use(ev_write, cwd=tmp_path)["decision"] == "allow"


def test_read_only_blocks_writes_sql_and_http_mutations(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AI_HARNESS_READ_ONLY", "1")
    monkeypatch.delenv("AI_HARNESS_RO_OVERRIDE", raising=False)

    assert harness.evaluate_pre_tool_use(
        {"toolCall": {"name": "write_file", "args": {"Path": str(tmp_path / "a.md")}}}, cwd=tmp_path
    )["decision"] == "deny"

    assert harness.evaluate_pre_tool_use(
        {"toolCall": {"name": "read_file", "args": {"Path": str(tmp_path / "a.md")}}}, cwd=tmp_path
    )["decision"] == "allow"

    assert harness.evaluate_pre_tool_use(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "psql -c 'SELECT 1'"}}}, cwd=tmp_path
    )["decision"] == "allow"

    assert harness.evaluate_pre_tool_use(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "psql -c 'DELETE FROM orders'"}}}, cwd=tmp_path
    )["decision"] == "deny"

    assert harness.evaluate_pre_tool_use(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "curl -X POST https://api.example.com/v1/query"}}},
        cwd=tmp_path,
    )["decision"] == "deny"


def test_project_override_allows_credential_fallback_and_whitelisted_post(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("AI_HARNESS_READ_ONLY", raising=False)
    monkeypatch.delenv("AI_HARNESS_RO_OVERRIDE", raising=False)
    cfg_dir = tmp_path / ".ai-harness"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "read-only-policy.json").write_text(
        json.dumps(
            {
                "mode": "read_only",
                "override": {
                    "reason": "RO DB account not yet provisioned; using existing full account for SELECT only",
                    "scopes": ["credential_fallback", "http_post_read"],
                    "allow_http_post_hosts": ["api.example.com"],
                    "expires_on": "2099-12-31",
                },
            }
        ),
        encoding="utf-8",
    )

    # Whitelisted POST read downgrades to force_ask with override audit
    res_post = harness.evaluate_pre_tool_use(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "curl -X POST https://api.example.com/v1/query"}}},
        cwd=tmp_path,
    )
    assert res_post["decision"] == "force_ask"
    assert "override_applied" in res_post

    # Non-whitelisted host stays denied
    res_other = harness.evaluate_pre_tool_use(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "curl -X POST https://evil.example.org/submit"}}},
        cwd=tmp_path,
    )
    assert res_other["decision"] == "deny"

    # Mutating SQL stays denied even under credential_fallback override
    res_sql = harness.evaluate_pre_tool_use(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "psql -c 'UPDATE users SET active=false'"}}},
        cwd=tmp_path,
    )
    assert res_sql["decision"] == "deny"


def test_expired_override_fails_closed(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("AI_HARNESS_READ_ONLY", raising=False)
    monkeypatch.delenv("AI_HARNESS_RO_OVERRIDE", raising=False)
    cfg_dir = tmp_path / ".ai-harness"
    cfg_dir.mkdir(parents=True)
    (cfg_dir / "read-only-policy.json").write_text(
        json.dumps(
            {
                "mode": "read_only",
                "override": {
                    "reason": "expired exception",
                    "scopes": ["http_post_read", "write_tools"],
                    "allow_http_post_hosts": ["api.example.com"],
                    "expires_on": "2020-01-01",
                },
            }
        ),
        encoding="utf-8",
    )

    assert harness.evaluate_pre_tool_use(
        {"toolCall": {"name": "write_file", "args": {"Path": str(tmp_path / "a.md")}}}, cwd=tmp_path
    )["decision"] == "deny"
    assert harness.evaluate_pre_tool_use(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "curl -X POST https://api.example.com/v1/query"}}},
        cwd=tmp_path,
    )["decision"] == "deny"


def test_env_override_works(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AI_HARNESS_READ_ONLY", "1")
    monkeypatch.setenv("AI_HARNESS_RO_OVERRIDE", "http_post_read:temp graphql read")
    res = harness.evaluate_pre_tool_use(
        {"toolCall": {"name": "run_command", "args": {"CommandLine": "curl -X POST https://api.example.com/graphql"}}},
        cwd=tmp_path,
    )
    assert res["decision"] == "force_ask"
    assert "temp graphql read" in res.get("override_applied", "")


def test_http_post_override_never_covers_other_write_methods(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("AI_HARNESS_READ_ONLY", "1")
    monkeypatch.setenv("AI_HARNESS_RO_OVERRIDE", "http_post_read:temp graphql read")
    url = "https://api.example.com/v1/items"
    for cmd in (
        f"curl -X DELETE {url}",
        f"curl --request=PUT {url}",
        f"curl -XPATCH {url}",
        f"curl -X POST {url} && curl -X DELETE {url}",
    ):
        res = harness.evaluate_pre_tool_use({"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}, cwd=tmp_path)
        assert res["decision"] == "deny", cmd
