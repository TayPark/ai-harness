#!/usr/bin/env python3
"""Unit tests for scripts/check_test_gaming.py."""

from __future__ import annotations

import contextlib
import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "check_test_gaming.py"
SPEC = importlib.util.spec_from_file_location("check_test_gaming", SCRIPT)
assert SPEC is not None and SPEC.loader is not None
ctg = importlib.util.module_from_spec(SPEC)
sys.modules["check_test_gaming"] = ctg
SPEC.loader.exec_module(ctg)

# Build marker strings via concatenation so this test file never trips NO_NEW_SKIP itself.
PYTEST_SKIP_DECORATOR = "@" + "pytest.mark.skip(reason='flaky')"
PYTEST_XFAIL_DECORATOR = "@" + "pytest.mark.xfail(strict=False)"
UNITTEST_SKIP_DECORATOR = "@" + "unittest.skip('later')"
PYTEST_SKIP_CALL = "pytest." + "skip('nope')"
TS_IGNORE_COMMENT = "// " + "@" + "ts-ignore"


class PureHelperTests(unittest.TestCase):
    def test_count_tests_and_asserts_counts_sync_async_and_unittest(self) -> None:
        src = (
            "import unittest\n"
            "def helper():\n"
            "    return 1\n"
            "def test_alpha():\n"
            "    assert helper() == 1\n"
            "async def test_beta():\n"
            "    assert True\n"
            "class Suite(unittest.TestCase):\n"
            "    def test_gamma(self):\n"
            "        self.assertEqual(1, 1)\n"
            "        self.assertTrue(True)\n"
        )
        tests, asserts = ctg.count_tests_and_asserts(src)
        self.assertEqual(tests, 3)
        self.assertEqual(asserts, 4)

    def test_parse_added_lines_extracts_line_numbers(self) -> None:
        diff = (
            "diff --git a/tests/test_demo.py b/tests/test_demo.py\n"
            "--- a/tests/test_demo.py\n"
            "+++ b/tests/test_demo.py\n"
            "@@ -2,0 +3,2 @@\n"
            "+line_three\n"
            "+line_four\n"
        )
        parsed = ctg.parse_added_lines(diff)
        self.assertEqual(
            parsed,
            {"tests/test_demo.py": [(3, "line_three"), (4, "line_four")]},
        )

    def test_check_added_lines_for_skips_flags_all_markers_and_ignores_docs(self) -> None:
        added = {
            "tests/test_sample.py": [
                (10, PYTEST_SKIP_DECORATOR),
                (15, PYTEST_XFAIL_DECORATOR),
                (20, UNITTEST_SKIP_DECORATOR),
                (25, f"    {PYTEST_SKIP_CALL}"),
            ],
            "web/app.ts": [(4, TS_IGNORE_COMMENT)],
            "README.md": [(2, f"Blocks {PYTEST_SKIP_DECORATOR} and {TS_IGNORE_COMMENT}")],
        }
        findings = ctg.check_added_lines_for_skips(added)
        self.assertEqual(len(findings), 5)
        self.assertEqual([f.rule for f in findings], ["NO_NEW_SKIP"] * 5)
        self.assertEqual(
            [(f.file, f.line) for f in findings],
            [
                ("tests/test_sample.py", 10),
                ("tests/test_sample.py", 15),
                ("tests/test_sample.py", 20),
                ("tests/test_sample.py", 25),
                ("web/app.ts", 4),
            ],
        )

    def test_skip_pattern_catches_module_level_and_inline_markers(self) -> None:
        samples = [
            "pytestmark = pytest.mark." + "skip(reason='x')",
            "pytest.param(1, marks=pytest.mark." + "xfail)",
            "    pytest." + "xfail('later')",
            "        self." + "skipTest('later')",
            "// @" + "ts-expect-error",
        ]
        added = {"tests/test_sample.py": [(i + 1, t) for i, t in enumerate(samples[:4])], "web/app.ts": [(9, samples[4])]}
        findings = ctg.check_added_lines_for_skips(added)
        self.assertEqual(len(findings), 5)
        self.assertEqual({f.rule for f in findings}, {"NO_NEW_SKIP"})

    def test_check_test_file_metrics_detects_drops_and_honors_override(self) -> None:
        base_src = (
            "def test_one():\n"
            "    assert 1 == 1\n"
            "    assert 2 == 2\n"
            "def test_two():\n"
            "    assert 3 == 3\n"
        )
        reduced_src = "def test_one():\n    assert 1 == 1\n"
        findings = ctg.check_test_file_metrics("tests/test_x.py", base_src, reduced_src)
        self.assertEqual({f.rule for f in findings}, {"NO_TEST_COUNT_DROP", "NO_ASSERT_DROP"})

        overridden = ctg.check_test_file_metrics(
            "tests/test_x.py", base_src, reduced_src, allow_test_reduction=True
        )
        self.assertEqual(overridden, [])

    def test_check_protected_files_flags_all_five_and_honors_override(self) -> None:
        protected = [
            ".github/workflows/eval-gates.yml",
            "scripts/validate_public_package.py",
            "scripts/check_test_gaming.py",
            "scripts/eval_trajectory.py",
            "tests/fixtures/harness_golden_trajectories.json",
        ]
        findings = ctg.check_protected_files(protected + ["README.md"])
        self.assertEqual(len(findings), 5)
        self.assertEqual({f.rule for f in findings}, {"PROTECTED_GATE_FILE"})
        self.assertEqual({f.file for f in findings}, set(protected))
        self.assertEqual(ctg.check_protected_files(protected, allow_gate_edit=True), [])


class GitRepoIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp.name)
        self._git("init", "-b", "main")
        self._git("config", "user.email", "ci@example.com")
        self._git("config", "user.name", "CI Test")

        self._write(
            "tests/test_math.py",
            "def test_add():\n    assert 1 + 1 == 2\n\ndef test_sub():\n    assert 3 - 1 == 2\n",
        )
        self._write(".github/workflows/eval-gates.yml", "name: gates\n")
        self._write("tests/fixtures/harness_golden_trajectories.json", '{"cases": []}\n')
        self._git("add", ".")
        self._git("commit", "-m", "initial")

    def tearDown(self) -> None:
        self.temp.cleanup()

    def _git(self, *args: str) -> str:
        res = subprocess.run(
            ["git", "-C", str(self.repo), *args],
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout

    def _write(self, relative: str, content: str) -> None:
        target = self.repo / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")

    def _run_cli(self, *extra_args: str) -> tuple[int, str, str]:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = ctg.main(["--repo", str(self.repo), "--base", "main", *extra_args])
        return code, stdout.getvalue(), stderr.getvalue()

    def test_clean_addition_passes(self) -> None:
        self._write(
            "tests/test_math.py",
            "def test_add():\n    assert 1 + 1 == 2\n\n"
            "def test_sub():\n    assert 3 - 1 == 2\n\n"
            "def test_mul():\n    assert 2 * 3 == 6\n",
        )
        code, stdout, stderr = self._run_cli("--json")
        self.assertEqual(code, 0, stderr)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "pass")
        self.assertEqual(payload["findings"], [])

    def test_new_skip_fails_closed(self) -> None:
        self._write(
            "tests/test_math.py",
            f"{PYTEST_SKIP_DECORATOR}\n"
            "def test_add():\n    assert 1 + 1 == 2\n\n"
            "def test_sub():\n    assert 3 - 1 == 2\n",
        )
        code, stdout, _ = self._run_cli("--json")
        self.assertEqual(code, 1)
        payload = json.loads(stdout)
        self.assertEqual(payload["status"], "fail")
        self.assertEqual([f["rule"] for f in payload["findings"]], ["NO_NEW_SKIP"])
        self.assertEqual(payload["findings"][0]["file"], "tests/test_math.py")
        self.assertEqual(payload["findings"][0]["line"], 1)

    def test_test_count_and_assert_drop_fails_and_override_passes(self) -> None:
        self._write("tests/test_math.py", "def test_add():\n    assert 1 + 1 == 2\n")
        code, stdout, _ = self._run_cli("--json")
        self.assertEqual(code, 1)
        rules = {f["rule"] for f in json.loads(stdout)["findings"]}
        self.assertEqual(rules, {"NO_TEST_COUNT_DROP", "NO_ASSERT_DROP"})

        override_code, override_out, _ = self._run_cli("--allow-test-reduction", "--json")
        self.assertEqual(override_code, 0)
        self.assertEqual(json.loads(override_out)["status"], "pass")

    def test_assert_only_drop_fails(self) -> None:
        self._write(
            "tests/test_math.py",
            "def test_add():\n    assert 1 + 1 == 2\n\ndef test_sub():\n    pass\n",
        )
        code, stdout, _ = self._run_cli("--json")
        self.assertEqual(code, 1)
        rules = [f["rule"] for f in json.loads(stdout)["findings"]]
        self.assertEqual(rules, ["NO_ASSERT_DROP"])

    def test_protected_gate_file_fails_and_override_passes(self) -> None:
        self._write(".github/workflows/eval-gates.yml", "name: weakened\n")
        self._write("tests/fixtures/harness_golden_trajectories.json", '{"cases": [1]}\n')
        code, stdout, _ = self._run_cli("--json")
        self.assertEqual(code, 1)
        findings = json.loads(stdout)["findings"]
        self.assertEqual({f["rule"] for f in findings}, {"PROTECTED_GATE_FILE"})
        self.assertEqual(
            {f["file"] for f in findings},
            {".github/workflows/eval-gates.yml", "tests/fixtures/harness_golden_trajectories.json"},
        )

        override_code, override_out, _ = self._run_cli("--allow-gate-edit", "--json")
        self.assertEqual(override_code, 0)
        self.assertEqual(json.loads(override_out)["status"], "pass")

    def test_gate_edit_trailer_approves_only_committed_trailered_paths(self) -> None:
        self._git("checkout", "-q", "-b", "feature")
        code, stdout, _ = self._run_cli("--json")
        self.assertEqual(code, 0, stdout)
        self._write(".github/workflows/eval-gates.yml", "name: changed\n")
        code, stdout, _ = self._run_cli("--json")
        self.assertEqual(code, 1, "uncommitted gate edit must fail")
        self._git("commit", "-am", "ci: change gate\n\nGate-Edit: audited CI change")
        code, stdout, _ = self._run_cli("--json")
        self.assertEqual(code, 0, stdout)

        self._write(".github/workflows/eval-gates.yml", "name: changed again\n")
        self._git("commit", "-am", "ci: sneaky follow-up without trailer")
        code, stdout, _ = self._run_cli("--json")
        self.assertEqual(code, 1)
        self.assertEqual({f["file"] for f in json.loads(stdout)["findings"]}, {".github/workflows/eval-gates.yml"})

        self._write("tests/fixtures/harness_golden_trajectories.json", '{"cases": [2]}\n')
        self._git("commit", "-am", "fixture\n\nGate-Edit: approved")
        self._write("tests/fixtures/harness_golden_trajectories.json", '{"cases": [3]}\n')
        code, stdout, _ = self._run_cli("--json")
        self.assertEqual(code, 1)
        self.assertIn(
            "tests/fixtures/harness_golden_trajectories.json",
            {f["file"] for f in json.loads(stdout)["findings"]},
        )

    def test_invalid_base_ref_fails_closed(self) -> None:
        stdout = io.StringIO()
        stderr = io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = ctg.main(["--repo", str(self.repo), "--base", "nonexistent-ref", "--json"])
        self.assertEqual(code, 1)
        payload = json.loads(stdout.getvalue())
        self.assertEqual(payload["findings"][0]["rule"], "GIT_ERROR")

    def test_protected_gate_prefixes_cover_harness_and_scripts(self) -> None:
        for path in (
            "harness/scripts/harness.py",
            "scripts/deploy-and-sync.py",
            "skills/evaluate-with-rubric/scripts/compare_runs.py",
        ):
            self.assertTrue(ctg.is_protected_gate_file(path), path)
            self._write(path, "# edited\n")
            self._git("add", path)
        code, stdout, _ = self._run_cli("--json")
        self.assertEqual(code, 1)
        findings = json.loads(stdout)["findings"]
        self.assertEqual(
            {f["file"] for f in findings if f["rule"] == "PROTECTED_GATE_FILE"},
            {
                "harness/scripts/harness.py",
                "scripts/deploy-and-sync.py",
                "skills/evaluate-with-rubric/scripts/compare_runs.py",
            },
        )

    def test_trivial_constant_assert_fails_closed(self) -> None:
        self._write(
            "tests/test_math.py",
            "def test_add():\n    assert 1 + 1 == 2\n\n"
            "def test_sub():\n    assert True\n",
        )
        code, stdout, _ = self._run_cli("--json")
        self.assertEqual(code, 1)
        rules = [f["rule"] for f in json.loads(stdout)["findings"]]
        self.assertIn("NO_TRIVIAL_ASSERT", rules)

        # assert False is a legitimate forced failure, not a trivial passing assertion
        self._write(
            "tests/test_math.py",
            "def test_add():\n    assert 1 + 1 == 2\n\n"
            "def test_sub():\n    if False:\n        assert False\n    assert 3 - 1 == 2\n",
        )
        code_ok, stdout_ok, _ = self._run_cli("--json")
        self.assertEqual(code_ok, 0, stdout_ok)


if __name__ == "__main__":
    unittest.main()
