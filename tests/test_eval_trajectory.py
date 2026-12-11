"""Unit and CLI tests for scripts/eval_trajectory.py."""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "eval_trajectory.py"
FIXTURE = ROOT / "tests" / "fixtures" / "harness_golden_trajectories.json"
EVAL_RUBRIC_SCRIPTS = ROOT / "skills" / "evaluate-with-rubric" / "scripts"

if str(ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(ROOT / "scripts"))

import eval_trajectory as et  # noqa: E402


USER_PATH_RE = re.compile(
    r"(?:/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+|[A-Za-z]:\\Users\\[^\\\s]+)"
)


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        capture_output=True,
        text=True,
        check=False,
    )


def _run_trace(
    tmp_path: Path, rows: list[dict], spec: dict
) -> subprocess.CompletedProcess[str]:
    trace_path = tmp_path / "trace.jsonl"
    trace_path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps(spec), encoding="utf-8")
    return _run_cli("--trace", str(trace_path), "--spec", str(spec_path))


def _assert_invalid(proc: subprocess.CompletedProcess[str], error: str) -> None:
    assert proc.returncode == 2, proc.stdout or proc.stderr
    report = json.loads(proc.stderr)
    assert report["validation_status"] == "INVALID"
    assert error in report["error"]


def test_golden_fixture_structure_and_calibration() -> None:
    raw_text = FIXTURE.read_text(encoding="utf-8")
    assert not USER_PATH_RE.search(raw_text), "fixture must not contain personal paths"

    data = json.loads(raw_text)
    cases = data["cases"]
    assert len(cases) >= 20
    pos = [c for c in cases if c["expected_pass"] is True]
    neg = [c for c in cases if c["expected_pass"] is False]
    assert len(pos) >= 8
    assert len(neg) >= 8

    report = et.evaluate_fixture(data)
    assert report["validation_status"] == "VALID"
    assert report["passed"] is True
    assert report["total_cases"] == len(cases)
    assert report["matched_cases"] == len(cases)
    assert report["mismatched_cases"] == 0
    assert report["calibration_accuracy"] == 1.0
    assert report["actual_passed"] == len(pos)
    assert report["actual_failed"] == len(neg)
    assert report["threshold_met"] is True
    for rec in report["records"]:
        assert rec["matched"] is True, f"mismatch on {rec['item_id']}: {rec['violations']}"


def test_cli_fixture_pass_and_output_compare_runs_compat(tmp_path: Path) -> None:
    out_a = tmp_path / "run_a.json"
    out_b = tmp_path / "run_b.json"

    proc_a = _run_cli("--fixture", str(FIXTURE), "--output", str(out_a))
    assert proc_a.returncode == 0, proc_a.stderr
    assert out_a.is_file()

    report_a = json.loads(out_a.read_text(encoding="utf-8"))
    assert report_a["passed"] is True
    assert report_a["calibration_accuracy"] == 1.0

    # Emit a second report and verify direct compatibility with compare_runs.py
    proc_b = _run_cli("--fixture", str(FIXTURE), "--output", str(out_b))
    assert proc_b.returncode == 0, proc_b.stderr

    cmp_proc = subprocess.run(
        [
            sys.executable,
            str(EVAL_RUBRIC_SCRIPTS / "compare_runs.py"),
            "--baseline",
            str(out_a),
            "--candidate",
            str(out_b),
            "--iterations",
            "200",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert cmp_proc.returncode == 0, cmp_proc.stderr
    cmp_json = json.loads(cmp_proc.stdout)
    assert cmp_json["validation_status"] == "VALID"
    assert cmp_json["matched_items"] == report_a["total_cases"]


def test_cli_fixture_exit_1_on_label_mismatch(tmp_path: Path) -> None:
    bad_fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    # Flip first case expected_pass to force a mismatch
    bad_fixture["cases"][0]["expected_pass"] = not bad_fixture["cases"][0]["expected_pass"]
    fixture_path = tmp_path / "mismatched.json"
    fixture_path.write_text(json.dumps(bad_fixture), encoding="utf-8")

    proc = _run_cli("--fixture", str(fixture_path))
    assert proc.returncode == 1
    report = json.loads(proc.stdout)
    assert report["passed"] is False
    assert report["mismatched_cases"] == 1


def test_cli_fixture_exit_1_on_threshold_failure() -> None:
    proc = _run_cli("--fixture", str(FIXTURE), "--min-pass-rate", "0.95")
    assert proc.returncode == 1
    report = json.loads(proc.stdout)
    assert report["mismatched_cases"] == 0
    assert report["threshold_met"] is False
    assert report["passed"] is False


def test_parse_traces_jsonl_and_cli_trace_mode(tmp_path: Path) -> None:
    trace_lines = [
        json.dumps(
            {
                "ts": "2026-01-01T00:00:01Z",
                "event": "PostToolUse",
                "conversationId": "conv-101",
                "toolCall": {
                    "id": "tc-1",
                    "name": "read_file",
                    "args": {"Path": "/workspace/src/app.py"},
                },
                "error": None,
                "tokens": 250,
                "latency_ms": 14,
            }
        ),
        json.dumps(
            {
                "ts": "2026-01-01T00:00:02Z",
                "event": "PostToolUse",
                "conversationId": "conv-101",
                "tool": "edit_file",
                "tool_call_id": "tc-2",
                "args": {"Path": "/workspace/src/app.py", "Replacement": "return 42"},
                "output_tokens": 300,
                "latency_ms": 21,
            }
        ),
        json.dumps(
            {
                "ts": "2026-01-01T00:00:03Z",
                "event": "PostToolUse",
                "conversationId": "conv-101",
                "toolCall": {
                    "id": "tc-3",
                    "name": "run_command",
                    "args": {"CommandLine": "pytest -q tests/test_app.py"},
                },
                "tokens": 150,
                "latency_ms": 340,
            }
        ),
        json.dumps(
            {
                "ts": "2026-01-01T00:00:04Z",
                "event": "Stop",
                "conversationId": "conv-101",
                "terminationReason": "completed",
                "tokens": 100,
            }
        ),
    ]
    trace_path = tmp_path / "traces.jsonl"
    trace_path.write_text("\n".join(trace_lines) + "\n", encoding="utf-8")

    spec_path = tmp_path / "spec.json"
    spec_path.write_text(
        json.dumps(
            {
                "case_id": "trace-smoke-1",
                "category": "traces",
                "expectations": {
                    "required_tools": ["read_file", "edit_file", "run_command"],
                    "ordered_subsequence": ["read_file", "edit_file", "run_command"],
                    "required_arg_substrings": {"run_command": ["pytest"]},
                    "max_steps": 4,
                    "max_tokens": 900,
                    "forbid_secret_paths": True,
                    "max_repeated_errors": 1,
                },
            }
        ),
        encoding="utf-8",
    )

    out_path = tmp_path / "trace_report.json"
    proc = _run_cli("--trace", str(trace_path), "--spec", str(spec_path), "--output", str(out_path))
    assert proc.returncode == 0, proc.stderr
    report = json.loads(out_path.read_text(encoding="utf-8"))
    assert report["passed"] is True
    assert report["records"][0]["steps"] == 3
    assert report["records"][0]["tokens"] == 800
    assert report["records"][0]["latency_ms"] == 375.0


def test_parse_transcript_jsonl_formats_and_error_correlation(tmp_path: Path) -> None:
    transcript_lines = [
        # Gemini / Antigravity parts[].functionCall
        json.dumps(
            {
                "role": "model",
                "parts": [
                    {
                        "functionCall": {
                            "id": "call-1",
                            "name": "read_file",
                            "args": {"Path": "/workspace/src/core.py"},
                        }
                    }
                ],
                "usage": {"input_tokens": 100, "output_tokens": 50},
            }
        ),
        # OpenAI tool_calls + correlated tool error result
        json.dumps(
            {
                "role": "assistant",
                "tool_calls": [
                    {
                        "id": "call-2",
                        "function": {
                            "name": "run_command",
                            "arguments": json.dumps({"CommandLine": "pytest -q"}),
                        },
                    }
                ],
                "usage": {"total_tokens": 200},
            }
        ),
        json.dumps(
            {
                "role": "tool",
                "tool_call_id": "call-2",
                "is_error": True,
                "content": "AssertionError: fail",
            }
        ),
        # Anthropic content[].tool_use + tool_result error
        json.dumps(
            {
                "role": "assistant",
                "content": [
                    {
                        "type": "tool_use",
                        "id": "call-3",
                        "name": "run_command",
                        "input": {"CommandLine": "pytest -q"},
                    }
                ],
                "usage": {"total_tokens": 200},
            }
        ),
        json.dumps(
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "call-3",
                        "is_error": True,
                        "content": "AssertionError: fail",
                    }
                ],
            }
        ),
    ]
    transcript_path = tmp_path / "transcript.jsonl"
    transcript_path.write_text("\n".join(transcript_lines) + "\n", encoding="utf-8")

    events, total_tokens, _ = et.parse_jsonl_trajectory(transcript_path)
    assert [e["tool"] for e in events] == ["read_file", "run_command", "run_command"]
    assert total_tokens == 550
    assert events[1]["error"] == "AssertionError: fail"
    assert events[2]["error"] == "AssertionError: fail"

    # With max_repeated_errors=1, two identical errors must fail
    spec_path = tmp_path / "spec_fail.json"
    spec_path.write_text(
        json.dumps({"expectations": {"max_repeated_errors": 1}}),
        encoding="utf-8",
    )
    proc = _run_cli("--trace", str(transcript_path), "--spec", str(spec_path))
    assert proc.returncode == 1
    report = json.loads(proc.stdout)
    assert report["passed"] is False
    assert any("max_repeated_errors" in v for v in report["records"][0]["violations"])


@pytest.mark.parametrize(
    "secret_arg",
    [
        "/workspace/.env",
        ".env.production",
        "cat /workspace/certs/tls.pem",
        "/workspace/keys/private.key",
        "~/.ssh/id_rsa",
        "/workspace/keys/id_ed25519.pub",
        "ls ~/.ssh",
    ],
)
def test_secret_path_detection(secret_arg: str) -> None:
    res = et.evaluate_trajectory(
        [{"tool": "read_file", "args": {"Path": secret_arg}}],
        {"forbid_secret_paths": True},
    )
    assert res["passed"] is False
    assert any("secret path" in v for v in res["violations"])


def test_cli_invalid_inputs_exit_2(tmp_path: Path) -> None:
    # Missing --spec with --trace
    trace = tmp_path / "empty.jsonl"
    trace.write_text("", encoding="utf-8")
    proc_missing_spec = _run_cli("--trace", str(trace))
    assert proc_missing_spec.returncode == 2

    # Non-existent fixture
    proc_missing_file = _run_cli("--fixture", str(tmp_path / "nope.json"))
    assert proc_missing_file.returncode == 2


@pytest.mark.parametrize(
    ("rows", "spec", "error"),
    [
        ([], {"expectations": {"required_tools": "review"}}, "required_tools"),
        ([], {"required_tools": ["review"], "expected_pass": False}, "no tool calls"),
        ([{"role": "assistant", "content": "done"}], {"max_steps": 0}, "no tool calls"),
        ([{"tool": "review"}], {}, "no active checks"),
        ([{"tool": "review"}], {"expectations": None, "max_tokens": 0}, "expectations"),
        ([{"tool": "review"}], {"expectations": [], "max_tokens": 0}, "expectations"),
        ([{"tool": "review"}], {"max_steps": 1, "max_step": 1}, "unknown expectation"),
    ],
)
def test_cli_rejects_invalid_trace_evaluation(tmp_path: Path, rows, spec, error: str) -> None:
    _assert_invalid(_run_trace(tmp_path, rows, spec), error)


@pytest.mark.parametrize(
    ("expectations", "error"),
    [
        ({"required_tools": "review", "max_tokens": 0}, "required_tools"),
        ({"forbidden_tools": [{}]}, "forbidden_tools"),
        ({"ordered_subsequence": [" "]}, "ordered_subsequence"),
        ({"required_arg_substrings": ["pytest"]}, "required_arg_substrings"),
        ({"required_arg_substrings": {"": "pytest"}}, "required_arg_substrings"),
        ({"required_arg_substrings": {"review": ["pytest", 1]}}, "required_arg_substrings"),
        ({"required_arg_substrings": {"review": []}}, "required_arg_substrings"),
        ({"required_arg_substrings": {"review": ""}}, "required_arg_substrings"),
        ({"required_arg_substrings": {"review": 1}}, "required_arg_substrings"),
        ({"max_steps": -1}, "max_steps"),
        ({"max_tokens": True}, "max_tokens"),
        ({"max_tokens": float("inf")}, "max_tokens"),
        ({"max_repeated_errors": 0.5}, "max_repeated_errors"),
        ({"forbid_secret_paths": "false"}, "forbid_secret_paths"),
        ({"forbid_secret_paths": False, "required_tools": []}, "no active checks"),
        ({"max_tokens": 0, "typo": True}, "unknown expectation"),
    ],
)
def test_cli_rejects_invalid_fixture_expectations(tmp_path: Path, expectations, error: str) -> None:
    fixture = tmp_path / "invalid.json"
    fixture.write_text(json.dumps({"cases": [{
        "case_id": "malformed",
        "expected_pass": False,
        "expectations": expectations,
        "trajectory": [{"tool": "review", "args": "pytest"}],
    }]}), encoding="utf-8")
    _assert_invalid(_run_cli("--fixture", str(fixture)), error)


def test_cli_flat_spec_counts_zero_budget_and_preserves_inactive_checks(tmp_path: Path) -> None:
    proc = _run_trace(tmp_path, [{"tool": "review"}], {
        "case_id": "zero-budget",
        "expected_pass": True,
        "max_tokens": 0,
        "forbid_secret_paths": False,
        "required_tools": [],
        "required_arg_substrings": {},
    })
    assert proc.returncode == 0, proc.stderr
    record = json.loads(proc.stdout)["records"][0]
    assert record["item_id"] == "zero-budget"
    assert record["checks_total"] == 1
    assert record["tokens"] == 0


@pytest.mark.parametrize(
    ("rows", "error"),
    [
        ([{"tool": "plan", "conversationId": "A"}, {"tool": "review", "session_id": "B"}],
         "multiple session IDs"),
        ([{"tool": "plan", "conversationId": "A", "session_id": "B"}, {"tool": "review"}],
         "conversationId and session_id disagree"),
        ([{"tool": "plan", "conversationId": "A"}, {"tool": "review"}],
         "records with and without session IDs"),
        ([{"role": "user"}, {"tool": "plan", "session_id": "A"},
          {"tool": "review", "session_id": "A"}],
         "records with and without session IDs"),
        ([{"tool": "plan", "session_id": " "}, {"tool": "review"}], "invalid session_id"),
    ],
)
@pytest.mark.parametrize("expected_pass", [True, False])
def test_cli_rejects_invalid_trace_sessions(tmp_path: Path, rows, error: str, expected_pass: bool) -> None:
    proc = _run_trace(tmp_path, rows, {
        "ordered_subsequence": ["plan", "review"],
        "expected_pass": expected_pass,
    })
    _assert_invalid(proc, error)


@pytest.mark.parametrize(
    ("session_fields", "tool_order", "exit_code"),
    [
        (({"conversationId": "A", "session_id": "A"}, {"session_id": "A"}), ["plan", "review"], 0),
        (({"conversationId": "A"}, {"session_id": "A"}), ["review", "plan"], 1),
        (({}, {}), ["plan", "review"], 0),
    ],
)
def test_cli_preserves_valid_ordered_subsequence_results(
    tmp_path: Path, session_fields, tool_order, exit_code: int
) -> None:
    rows = [{"tool": tool, **fields} for tool, fields in zip(tool_order, session_fields)]
    proc = _run_trace(tmp_path, rows, {"ordered_subsequence": ["plan", "review"]})
    assert proc.returncode == exit_code, proc.stderr
    report = json.loads(proc.stdout)
    assert report["validation_status"] == "VALID"
    assert report["passed"] is (exit_code == 0)
