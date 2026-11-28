from __future__ import annotations

import fcntl
import json
import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HARNESS_SCRIPT = REPO_ROOT / "harness" / "scripts" / "harness.py"
sys.path.insert(0, str(HARNESS_SCRIPT.parent))
import harness  # noqa: E402


class HarnessLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.home = Path(self._tmp.name) / "fake-home"
        self.home.mkdir(parents=True)

        # Seed realistic pre-existing host configs with existing hooks and a local real skill dir
        (self.home / ".gemini" / "config" / "skills" / "local-only-skill").mkdir(parents=True)
        (self.home / ".gemini" / "config" / "skills" / "local-only-skill" / "SKILL.md").write_text("local\n", encoding="utf-8")
        os.symlink(
            str(REPO_ROOT / "skills" / "deprecated-removed-skill"),
            self.home / ".gemini" / "config" / "skills" / "deprecated-removed-skill",
        )
        (self.home / ".gemini" / "AGENTS.md").write_text("## 응답 지침\n@[RESPONSE.md](config/RESPONSE.md)\n", encoding="utf-8")
        (self.home / ".gemini" / "config" / "AGENTS.md").write_text("old gemini agents\n", encoding="utf-8")
        (self.home / ".gemini" / "config" / "RESPONSE.md").write_text("old gemini response\n", encoding="utf-8")
        (self.home / ".gemini" / "config" / "mcp_config.json").write_text('{"mcpServers":{"aside":{"command":"aside"}}}\n', encoding="utf-8")
        (self.home / ".gemini" / "config" / "hooks.json").write_text(
            json.dumps({"moshi-hook": {"enabled": True, "Stop": []}, "orca-status": {"PreInvocation": []}}, indent=2) + "\n",
            encoding="utf-8",
        )

        (self.home / ".claude" / "skills").mkdir(parents=True)
        (self.home / ".claude" / "CLAUDE.md").write_text("@AGENTS.md\nold claude\n", encoding="utf-8")
        (self.home / ".claude" / "AGENTS.md").write_text("old claude agents\n", encoding="utf-8")
        (self.home / ".claude" / "RESPONSE.md").write_text("old claude response\n", encoding="utf-8")
        (self.home / ".claude" / "settings.json").write_text(
            json.dumps(
                {
                    "model": "opus",
                    "hooks": {
                        "SessionStart": [
                            {"hooks": [{"type": "command", "command": "echo existing-gsd"}]},
                            {"hooks": [{"type": "command", "command": "echo existing-orca"}]},
                        ]
                    },
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

        (self.home / ".codex" / "skills").mkdir(parents=True)
        (self.home / ".codex" / "AGENTS.md").write_text("old codex agents\n", encoding="utf-8")
        (self.home / ".codex" / "RESPONSE.md").write_text("old codex response\n", encoding="utf-8")
        (self.home / ".codex" / "config.toml").write_text('model = "gpt-6.2-sol"\n', encoding="utf-8")
        (self.home / ".codex" / "hooks.json").write_text(
            json.dumps(
                {
                    "hooks": {
                        "SessionStart": [
                            {"hooks": [{"type": "command", "command": "echo existing-lpm"}]}
                        ]
                    }
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_full_lifecycle_idempotency_and_exact_rollback(self) -> None:
        orig_gemini_legacy = (self.home / ".gemini" / "AGENTS.md").read_text(encoding="utf-8")
        orig_gemini_agents = (self.home / ".gemini" / "config" / "AGENTS.md").read_text(encoding="utf-8")
        orig_claude_md = (self.home / ".claude" / "CLAUDE.md").read_text(encoding="utf-8")
        orig_claude_agents = (self.home / ".claude" / "AGENTS.md").read_text(encoding="utf-8")
        orig_claude_settings = (self.home / ".claude" / "settings.json").read_text(encoding="utf-8")
        orig_codex_hooks = (self.home / ".codex" / "hooks.json").read_text(encoding="utf-8")

        # 1. Backup -> verify hardened permissions
        bdir = harness.cmd_backup(self.home, quiet=True)
        self.assertEqual(stat.S_IMODE(harness.backup_root_for(self.home).stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(bdir.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE((bdir / "manifest.json").stat().st_mode), 0o600)
        self.assertEqual(
            stat.S_IMODE((bdir / "files" / ".gemini" / "config" / "mcp_config.json").stat().st_mode),
            0o600,
        )

        # 2. Sync -> verify compiled instructions, retired duplicates, roles copies, preserved hooks, real dir untouched
        harness.cmd_sync(self.home, skip_hooks=False, quiet=True)
        self.assertEqual(harness.cmd_doctor(self.home, skip_repo_validate=True), 0)

        self.assertFalse((self.home / ".claude" / "AGENTS.md").exists())
        self.assertFalse((self.home / ".gemini" / "AGENTS.md").exists())
        self.assertTrue((self.home / ".gemini" / "config" / "skills" / "local-only-skill" / "SKILL.md").is_file())
        self.assertTrue((self.home / ".codex" / "roles" / "reviewer.md").is_file())
        self.assertFalse((self.home / ".codex" / "roles" / "reviewer.md").is_symlink())

        claude_settings = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(len(claude_settings["hooks"]["SessionStart"]), 3)
        gemini_hooks = json.loads((self.home / ".gemini" / "config" / "hooks.json").read_text(encoding="utf-8"))
        self.assertIn("moshi-hook", gemini_hooks)
        self.assertIn("orca-status", gemini_hooks)
        self.assertIn(harness.ANTIGRAVITY_HOOK_KEY, gemini_hooks)

        # 3. Second sync -> idempotency (zero duplicate hooks)
        harness.cmd_sync(self.home, skip_hooks=False, quiet=True)
        claude_settings_2 = json.loads((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"))
        self.assertEqual(len(claude_settings_2["hooks"]["SessionStart"]), 3)
        codex_hooks_2 = json.loads((self.home / ".codex" / "hooks.json").read_text(encoding="utf-8"))
        self.assertEqual(len(codex_hooks_2["hooks"]["SessionStart"]), 2)

        # 4. Restore latest -> byte-for-byte equality + managed artifacts cleaned up
        harness.cmd_restore(self.home, "latest", quiet=True)
        self.assertEqual((self.home / ".gemini" / "AGENTS.md").read_text(encoding="utf-8"), orig_gemini_legacy)
        self.assertEqual((self.home / ".gemini" / "config" / "AGENTS.md").read_text(encoding="utf-8"), orig_gemini_agents)
        self.assertEqual((self.home / ".claude" / "CLAUDE.md").read_text(encoding="utf-8"), orig_claude_md)
        self.assertEqual((self.home / ".claude" / "AGENTS.md").read_text(encoding="utf-8"), orig_claude_agents)
        self.assertEqual((self.home / ".claude" / "settings.json").read_text(encoding="utf-8"), orig_claude_settings)
        self.assertEqual((self.home / ".codex" / "hooks.json").read_text(encoding="utf-8"), orig_codex_hooks)
        self.assertFalse((self.home / ".codex" / "roles" / "reviewer.md").exists())
        self.assertFalse((self.home / ".codex" / "skills" / "anti-slop").exists())
        self.assertTrue((self.home / ".gemini" / "config" / "skills" / "local-only-skill" / "SKILL.md").is_file())

    def test_hook_sync_json_fast_and_no_sync_guard(self) -> None:
        env = os.environ.copy()
        env["AI_HARNESS_NO_SYNC"] = "1"
        start = time.monotonic()
        proc = subprocess.run(
            [sys.executable, str(HARNESS_SCRIPT), "hook-sync", "--json", "--home", str(self.home)],
            input='{"hookEventName":"SessionStart"}\n',
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=5,
            check=True,
        )
        elapsed = time.monotonic() - start
        self.assertEqual(proc.stdout.strip(), "{}")
        self.assertLess(elapsed, 1.5)

    def test_hook_sync_lock_contention_skips_cleanly(self) -> None:
        sdir = harness.state_dir_for(self.home)
        sdir.mkdir(parents=True, exist_ok=True)
        lock_path = sdir / ".sync.lock"
        with open(lock_path, "w", encoding="utf-8") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            rc = harness.run_hook_sync_worker(self.home)
            self.assertEqual(rc, 0)
            self.assertFalse((sdir / ".last_sync").exists())

    def test_jsonc_stripping(self) -> None:
        raw = '// header comment\n{\n  /* block */ "a": "http://example.com", "b": 1\n}\n'
        parsed = json.loads(harness.strip_jsonc(raw))
        self.assertEqual(parsed, {"a": "http://example.com", "b": 1})

    def test_doctor_detects_duplicate_section_and_banned_model(self) -> None:
        harness.cmd_sync(self.home, skip_hooks=False, quiet=True)
        self.assertEqual(harness.cmd_doctor(self.home, skip_repo_validate=True, check_runtime=True), 0)

        gemini_root = self.home / ".gemini" / "config" / "AGENTS.md"
        gemini_root.write_text(gemini_root.read_text(encoding="utf-8") + "\n# 응답 형식\n", encoding="utf-8")
        self.assertEqual(harness.cmd_doctor(self.home, skip_repo_validate=True), 1)

        # Re-sync clears duplicate; banned model in settings.json fails --check-runtime
        harness.cmd_sync(self.home, skip_hooks=False, quiet=True)
        (self.home / ".gemini" / "settings.json").write_text('{"model": "gemini-3.8-flash-tiered"}\n', encoding="utf-8")
        self.assertEqual(harness.cmd_doctor(self.home, skip_repo_validate=True, check_runtime=False), 0)
        self.assertEqual(harness.cmd_doctor(self.home, skip_repo_validate=True, check_runtime=True), 1)

    def test_validate_packet_all_types_and_failures(self) -> None:
        pkt_dir = self.home / "packets"
        pkt_dir.mkdir()
        art = pkt_dir / "diff.txt"
        art.write_text("ok diff\n", encoding="utf-8")
        art_sha = harness.sha256_file(art)

        valid_packets = {
            "TaskRequest": {
                "schema_version": "1.0",
                "task_id": "T-01",
                "role": "implementer",
                "base_sha": "abc123",
                "consent_ref": "user-req-1",
                "objective": "Update module",
                "write_scope": ["src/app.py"],
                "verification_commands": ["pytest"],
            },
            "ReturnPacket": {
                "schema_version": "1.0",
                "task_id": "T-01",
                "role": "implementer",
                "model_used": "gemini-4-hydrogen-medium",
                "status": "complete",
                "target_revision": "def456",
                "summary": "Done",
                "changed_files": ["src/app.py"],
                "evidence": ["pytest -> 1 passed"],
                "artifacts": [{"path": "diff.txt", "sha256": art_sha}],
            },
            "ReviewVerdict": {
                "schema_version": "1.0",
                "task_id": "T-01",
                "target_revision": "def456",
                "reviewer_model": "gemini-4-neon",
                "verdict": "PASS",
                "critical_findings": [],
                "non_blocking_notes": [],
                "checks_run": ["pytest"],
            },
            "EscalationPacket": {
                "schema_version": "1.0",
                "task_id": "T-01",
                "failure_type": "logic_fail",
                "attempts_made": 2,
                "uncommitted_state": "preserved",
                "error_trace_excerpt": "AssertionError",
                "root_cause_hypothesis": "Edge case",
                "decision_needed": "Confirm fallback",
            },
        }
        for ptype, payload in valid_packets.items():
            pfile = pkt_dir / f"{ptype}.json"
            pfile.write_text(json.dumps(payload), encoding="utf-8")
            ok, errs, _ = harness.validate_packet(pfile)
            self.assertTrue(ok, f"{ptype} failed: {errs}")

        # Bad artifact hash fails
        bad_ret = dict(valid_packets["ReturnPacket"])
        bad_ret["artifacts"] = [{"path": "diff.txt", "sha256": "0" * 64}]
        bad_ret_file = pkt_dir / "bad_ret.json"
        bad_ret_file.write_text(json.dumps(bad_ret), encoding="utf-8")
        ok, errs, _ = harness.validate_packet(bad_ret_file)
        self.assertFalse(ok)
        self.assertTrue(any("sha256 mismatch" in e for e in errs))

        # Oversized packet (> 4096 bytes) fails
        big = dict(valid_packets["TaskRequest"])
        big["objective"] = "x" * 4500
        big_file = pkt_dir / "big.json"
        big_file.write_text(json.dumps(big), encoding="utf-8")
        ok, errs, _ = harness.validate_packet(big_file)
        self.assertFalse(ok)
        self.assertTrue(any("4096 bytes" in e for e in errs))

    def test_check_scope_and_benchmark_logging(self) -> None:
        repo = self.home / "repo"
        (repo / "src").mkdir(parents=True)
        (repo / "src" / "allowed.py").write_text("v1\n", encoding="utf-8")
        (repo / "src" / "other.py").write_text("v1\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "init", "-q"], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.com"], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
        subprocess.run(["git", "-C", str(repo), "add", "."], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", "init"], check=True)
        base_sha = subprocess.check_output(["git", "-C", str(repo), "rev-parse", "HEAD"], text=True).strip()

        req_file = self.home / "task_req.json"
        req_file.write_text(
            json.dumps(
                {
                    "schema_version": "1.0",
                    "task_id": "T-02",
                    "role": "implementer",
                    "base_sha": base_sha,
                    "consent_ref": "user-req-2",
                    "objective": "Edit allowed.py",
                    "write_scope": ["src/allowed.py"],
                    "verification_commands": ["true"],
                }
            ),
            encoding="utf-8",
        )

        # In-scope modification passes
        (repo / "src" / "allowed.py").write_text("v2\n", encoding="utf-8")
        ok, errs, info = harness.check_scope(req_file, repo)
        self.assertTrue(ok, errs)
        self.assertEqual(info["violations"], [])

        # Out-of-scope untracked file fails
        (repo / "src" / "extra.py").write_text("bad\n", encoding="utf-8")
        ok, errs, info = harness.check_scope(req_file, repo)
        self.assertFalse(ok)
        self.assertIn("src/extra.py", info["violations"])

        # Benchmark logger writes valid JSONL
        bfile = harness.append_benchmark(self.home, {"role": "implementer", "model": "gemini-4-hydrogen", "host": "antigravity"})
        lines = bfile.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        rec = json.loads(lines[0])
        self.assertEqual(rec["role"], "implementer")
        self.assertTrue(rec["schema_valid"])


if __name__ == "__main__":
    unittest.main()
