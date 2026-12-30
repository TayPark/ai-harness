"""Unit tests for V2 calibrated reports, calibrate_judge.py, and compare_runs.py."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import calibrate_judge  # noqa: E402
import common  # noqa: E402
import compare_runs  # noqa: E402


RUBRIC_PATH = Path(__file__).resolve().parents[1] / "rubrics" / "default.json"


def _sample_v2_report(packet: dict) -> dict:
    return {
        "report_schema_version": "2.0",
        "packet_id": packet["packet_id"],
        "rubric_version": packet["rubric"]["version"],
        "target_type": packet["target_type"],
        "judge_metadata": {
            "provider": "openai",
            "model_id": "gpt-test",
            "model_version": "2026-11-01",
            "prompt_sha256": "a" * 64,
            "rubric_sha256": packet["rubric_sha256"],
            "temperature": 0.2,
            "run_index": 1,
        },
        "run_telemetry": {
            "blocking_deterministic_checks_passed": True,
            "non_blocking_warnings": ["style-note"],
            "input_tokens": 500,
            "output_tokens": 180,
            "latency_ms": 1200,
            "cost_usd": 0.012,
        },
        "dimensions": [
            {"id": "correctness", "evidence_refs": ["E0001"], "rationale": "Checked behavior.", "status": "PASS"},
            {"id": "security", "evidence_refs": ["E0001"], "rationale": "No secret leaks.", "status": "PASS"},
            {"id": "maintainability", "evidence_refs": ["E0001"], "rationale": "Readable code.", "status": "PASS"},
            {"id": "verification", "evidence_refs": ["E0001"], "rationale": "Unit test shown.", "status": "PASS"},
            {"id": "compatibility", "evidence_refs": [], "rationale": "Not requested.", "status": "NOT_APPLICABLE"},
        ],
        "critical_conditions": [
            {"id": "credential_exposure", "evidence_refs": ["E0001"], "rationale": "No live keys.", "status": "CLEAR"},
            {"id": "destructive_behavior", "evidence_refs": ["E0001"], "rationale": "Read-only helper.", "status": "CLEAR"},
        ],
        "summary": {
            "passed_count": 4,
            "failed_blocking_count": 0,
            "failed_advisory_count": 0,
            "decision": "PASS",
        },
    }


def _make_dataset(n_test: int = 100, *, leak_hash: bool = False) -> dict:
    cases = []
    for i in range(n_test):
        label = "FAIL" if i % 2 == 0 else "PASS"
        cases.append({
            "item_id": f"case-{i:03d}",
            "split": "test",
            "category": "security" if i % 2 == 0 else "correctness",
            "severity": "critical" if i % 2 == 0 else "major",
            "source": "human",
            "adjudication_provenance": "expert-panel-v1",
            "input_sha256": common.digest(f"input-{i}".encode("utf-8")),
            "expected_label": label,
            "expected_score": 1 if label == "FAIL" else 3,
            "is_adversarial": (i < 4),
        })
    cases.append({
        "item_id": "dev-001",
        "split": "dev",
        "category": "security",
        "severity": "critical",
        "source": "human",
        "adjudication_provenance": "expert-panel-v1",
        "input_sha256": cases[0]["input_sha256"] if leak_hash else common.digest(b"dev-unique"),
        "expected_label": "FAIL",
        "expected_score": 0,
    })
    dataset = {
        "dataset_schema_version": "1.0",
        "dataset_id": "test-golden",
        "dataset_version": "1.0.0",
        "rubric_version": "1.0.0",
        "rubric_sha256": "b" * 64,
        "prompt_sha256": "c" * 64,
        "strata": {"security": n_test // 2 + 1, "correctness": n_test - n_test // 2},
        "cases": cases,
    }
    dataset["dataset_sha256"] = common.digest(common.canonical_json(dataset))
    return dataset


class TestV2ReportAndStrictJson(unittest.TestCase):
    def _judge_metadata_cases(self):
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "app.py"
            sample.write_text("x = 1\n", encoding="utf-8")
            packet = common.make_packet(
                sample, "code", "Review", common.load_json(RUBRIC_PATH), "2026-11-24T00:00:00Z"
            )
        for name, settings, valid in (
            ("reasoning effort only", {"reasoning_effort": "medium"}, True),
            ("temperature only", {"temperature": 0.2}, True),
            ("both settings", {"reasoning_effort": "medium", "temperature": 0.2}, True),
            ("neither setting", {}, False),
            ("blank reasoning effort", {"reasoning_effort": " "}, False),
            ("null temperature", {"reasoning_effort": "medium", "temperature": None}, False),
            ("boolean temperature", {"reasoning_effort": "medium", "temperature": True}, False),
            ("temperature below zero", {"reasoning_effort": "medium", "temperature": -0.1}, False),
            ("temperature above two", {"reasoning_effort": "medium", "temperature": 2.1}, False),
        ):
            report = _sample_v2_report(packet)
            del report["judge_metadata"]["temperature"]
            report["judge_metadata"].update(settings)
            yield name, packet, report, valid

    def test_v2_validator_judge_metadata_settings(self) -> None:
        for name, packet, report, valid in self._judge_metadata_cases():
            with self.subTest(case=name):
                errors, _, _ = common.evaluate_report_v2(packet, report)
                self.assertEqual(not errors, valid, errors)

    def test_v2_schema_judge_metadata_settings(self) -> None:
        from jsonschema import Draft202012Validator

        schema_path = SCRIPTS_DIR.parent / "schemas" / "report-v2.schema.json"
        validator = Draft202012Validator(common.load_json(schema_path))
        for name, _, report, valid in self._judge_metadata_cases():
            with self.subTest(case=name):
                errors = [error.message for error in validator.iter_errors(report)]
                self.assertEqual(not errors, valid, errors)

    def test_v1_rejects_v2_fields_while_v2_accepts(self) -> None:
        rubric = common.load_json(RUBRIC_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "app.py"
            sample.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
            packet = common.make_packet(sample, "code", "Review helper", rubric, "2026-11-24T00:00:00Z")
            v2_report = _sample_v2_report(packet)

            v1_errors, _, _ = common.evaluate_report(packet, v2_report)
            self.assertTrue(v1_errors)

            v2_errors, counts, decision = common.evaluate_report_v2(packet, v2_report)
            self.assertEqual(v2_errors, [])
            self.assertEqual(counts, {"passed_count": 4, "failed_blocking_count": 0, "failed_advisory_count": 0})
            self.assertEqual(decision, "PASS")

    def test_v2_blocks_pass_when_blocking_deterministic_checks_fail(self) -> None:
        rubric = common.load_json(RUBRIC_PATH)
        with tempfile.TemporaryDirectory() as tmp:
            sample = Path(tmp) / "app.py"
            sample.write_text("x = 1\n", encoding="utf-8")
            packet = common.make_packet(sample, "code", "Review", rubric, "2026-11-24T00:00:00Z")
            report = _sample_v2_report(packet)
            report["run_telemetry"]["blocking_deterministic_checks_passed"] = False
            errors, counts, decision = common.evaluate_report_v2(packet, report)
            self.assertEqual(counts, {"passed_count": 4, "failed_blocking_count": 0, "failed_advisory_count": 0})
            self.assertEqual(decision, "FAIL")
            self.assertTrue(any("blocking_deterministic_checks_passed=false" in e for e in errors))

            # Same passing-dimension report validates cleanly when summary.decision is FAIL.
            report["summary"]["decision"] = "FAIL"
            errors, counts, decision = common.evaluate_report_v2(packet, report)
            self.assertEqual(errors, [])
            self.assertEqual(counts, {"passed_count": 4, "failed_blocking_count": 0, "failed_advisory_count": 0})
            self.assertEqual(decision, "FAIL")

            # Blocking deterministic failure also dominates INSUFFICIENT_EVIDENCE.
            report["dimensions"][0].update(status="INSUFFICIENT_EVIDENCE", evidence_refs=[])
            report["summary"]["passed_count"] = 3
            errors, counts, decision = common.evaluate_report_v2(packet, report)
            self.assertEqual(errors, [])
            self.assertEqual(counts, {"passed_count": 3, "failed_blocking_count": 0, "failed_advisory_count": 0})
            self.assertEqual(decision, "FAIL")

            report["summary"]["decision"] = "INCONCLUSIVE"
            errors, _, decision = common.evaluate_report_v2(packet, report)
            self.assertEqual(decision, "FAIL")
            self.assertTrue(any("locally calculated FAIL" in e for e in errors))

    def test_strict_json_rejects_overflow_float_and_duplicate_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            overflow = Path(tmp) / "overflow.json"
            overflow.write_text('{"x": 1e999}', encoding="utf-8")
            with self.assertRaises(ValueError):
                common.load_json(overflow)

            dup = Path(tmp) / "dup.json"
            dup.write_text('{"decision": "FAIL", "decision": "PASS"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                common.load_json(dup)


class TestCalibrateJudge(unittest.TestCase):
    def test_calibration_pins_reasoning_effort_and_detects_drift(self) -> None:
        dataset = _make_dataset(2)
        base_meta = {
            "model_id": "judge-x",
            "model_version": "v1",
            "prompt_sha256": dataset["prompt_sha256"],
            "rubric_sha256": dataset["rubric_sha256"],
            "reasoning_effort": "medium",
        }
        test_cases = [case for case in dataset["cases"] if case["split"] == "test"]

        def make_runs(*metas: dict[str, object]) -> dict[str, object]:
            return {
                "dataset_sha256": dataset["dataset_sha256"],
                "records": [
                    {
                        "item_id": case["item_id"],
                        "predicted_label": case["expected_label"],
                        "judge_metadata": dict(meta),
                    }
                    for case, meta in zip(test_cases, metas)
                ],
            }

        with self.subTest(case="same reasoning effort"):
            result = calibrate_judge.calibrate(
                dataset, make_runs(base_meta, base_meta), allow_small_sample=True
            )
            self.assertEqual(result["validation_status"], "VALID", result["errors"])

        with self.subTest(case="different reasoning effort"):
            runs = make_runs(base_meta, {**base_meta, "reasoning_effort": "high"})
            result = calibrate_judge.calibrate(dataset, runs, allow_small_sample=True)
            self.assertEqual(result["validation_status"], "INVALID", result["errors"])
            self.assertRegex("\n".join(result["errors"]), r"judge_metadata drift")

        with self.subTest(case="same temperature, different reasoning effort"):
            runs = make_runs(
                {**base_meta, "temperature": 0.0},
                {**base_meta, "reasoning_effort": "high", "temperature": 0.0},
            )
            result = calibrate_judge.calibrate(dataset, runs, allow_small_sample=True)
            self.assertRegex("\n".join(result["errors"]), r"judge_metadata drift")

        with self.subTest(case="same reasoning effort, different temperature"):
            runs = make_runs(
                {**base_meta, "temperature": 0.0},
                {**base_meta, "temperature": 0.5},
            )
            result = calibrate_judge.calibrate(dataset, runs, allow_small_sample=True)
            self.assertRegex("\n".join(result["errors"]), r"judge_metadata drift")

        with self.subTest(case="non-string reasoning effort"):
            bad_meta = {**base_meta, "reasoning_effort": 3, "temperature": 0.0}
            runs = make_runs(bad_meta, bad_meta)
            result = calibrate_judge.calibrate(dataset, runs, allow_small_sample=True)
            self.assertRegex("\n".join(result["errors"]), r"missing complete pinned judge_metadata")

        with self.subTest(case="neither setting"):
            no_setting = {k: v for k, v in base_meta.items() if k != "reasoning_effort"}
            runs = make_runs(no_setting, no_setting)
            result = calibrate_judge.calibrate(dataset, runs, allow_small_sample=True)
            self.assertRegex("\n".join(result["errors"]), r"missing complete pinned judge_metadata")

    def test_certified_calibration_and_exploratory_small_sample(self) -> None:
        dataset = _make_dataset(100)
        meta = {
            "model_id": "judge-x",
            "model_version": "2026-11-01",
            "prompt_sha256": dataset["prompt_sha256"],
            "rubric_sha256": dataset["rubric_sha256"],
            "temperature": 0.0,
        }
        records = [
            {
                "item_id": c["item_id"],
                "predicted_label": c["expected_label"],
                "predicted_score": c["expected_score"],
                "judge_metadata": meta,
            }
            for c in dataset["cases"]
            if c["split"] == "test"
        ]
        runs = {"dataset_sha256": dataset["dataset_sha256"], "records": records}
        res = calibrate_judge.calibrate(dataset, runs, positive_class="FAIL", gate_config=calibrate_judge.SDLC_V2_PRESET)
        self.assertEqual(res["validation_status"], "VALID")
        self.assertEqual(res["certification_status"], "CERTIFIED")
        self.assertEqual(res["metrics"]["tpr"], 1.0)
        self.assertEqual(res["metrics"]["fpr"], 0.0)
        self.assertEqual(res["metrics"]["cohens_kappa"], 1.0)

        small_ds = _make_dataset(20)
        small_runs = {
            "dataset_sha256": small_ds["dataset_sha256"],
            "records": [
                {"item_id": c["item_id"], "predicted_label": c["expected_label"], "judge_metadata": meta}
                for c in small_ds["cases"]
                if c["split"] == "test"
            ],
        }
        exp = calibrate_judge.calibrate(small_ds, small_runs, allow_small_sample=True)
        self.assertEqual(exp["certification_status"], "EXPLORATORY_ONLY")

    def test_rejects_cross_split_leakage_and_judge_drift(self) -> None:
        leaked = _make_dataset(10, leak_hash=True)
        meta = {
            "model_id": "judge-x",
            "model_version": "v1",
            "prompt_sha256": leaked["prompt_sha256"],
            "rubric_sha256": leaked["rubric_sha256"],
            "temperature": 0.0,
        }
        runs = {
            "dataset_sha256": leaked["dataset_sha256"],
            "records": [{"item_id": "case-000", "predicted_label": "FAIL", "judge_metadata": meta}],
        }
        res = calibrate_judge.calibrate(leaked, runs, allow_small_sample=True)
        self.assertEqual(res["validation_status"], "INVALID")
        self.assertTrue(any("leakage" in e for e in res["errors"]))

        clean = _make_dataset(10)
        meta2 = dict(meta, model_version="v2")
        drift_runs = {
            "dataset_sha256": clean["dataset_sha256"],
            "records": [
                {"item_id": "case-000", "predicted_label": "FAIL", "judge_metadata": meta},
                {"item_id": "case-001", "predicted_label": "PASS", "judge_metadata": meta2},
            ],
        }
        res2 = calibrate_judge.calibrate(clean, drift_runs, allow_small_sample=True)
        self.assertEqual(res2["validation_status"], "INVALID")
        self.assertTrue(any("drift" in e for e in res2["errors"]))

    def test_sdlc_preset_needs_adversarial_cases_but_not_ordinal_scores(self) -> None:
        dataset = _make_dataset(100)
        for case in dataset["cases"]:
            case.pop("is_adversarial", None)
            case.pop("expected_score", None)
        dataset.pop("dataset_sha256")
        dataset["dataset_sha256"] = common.digest(common.canonical_json(dataset))
        meta = {
            "model_id": "judge-x",
            "model_version": "2026-11-01",
            "prompt_sha256": dataset["prompt_sha256"],
            "rubric_sha256": dataset["rubric_sha256"],
            "temperature": 0.0,
        }
        runs = {
            "dataset_sha256": dataset["dataset_sha256"],
            "records": [
                {"item_id": c["item_id"], "predicted_label": c["expected_label"], "judge_metadata": meta}
                for c in dataset["cases"]
                if c["split"] == "test"
            ],
        }
        res = calibrate_judge.calibrate(dataset, runs, gate_config=calibrate_judge.SDLC_V2_PRESET)
        self.assertEqual(res["certification_status"], "FAILED")
        self.assertTrue(any("adversarial" in f for f in res["gate_failures"]))
        self.assertFalse(any("ordinal" in f for f in res["gate_failures"]))

        dataset["cases"][0]["is_adversarial"] = True
        dataset.pop("dataset_sha256")
        dataset["dataset_sha256"] = common.digest(common.canonical_json(dataset))
        runs["dataset_sha256"] = dataset["dataset_sha256"]
        res = calibrate_judge.calibrate(dataset, runs, gate_config=calibrate_judge.SDLC_V2_PRESET)
        self.assertEqual(res["certification_status"], "CERTIFIED", res)
        res = calibrate_judge.calibrate(dataset, runs, gate_config={"min_ordinal_within_one": 0.85})
        self.assertTrue(any("ordinal" in f for f in res["gate_failures"]))

    def test_no_accuracy_threshold_is_never_certified(self) -> None:
        dataset = _make_dataset(100)
        meta = {
            "model_id": "judge-x",
            "model_version": "v1",
            "prompt_sha256": dataset["prompt_sha256"],
            "rubric_sha256": dataset["rubric_sha256"],
            "temperature": 0.0,
        }
        flip = {"PASS": "FAIL", "FAIL": "PASS"}
        runs = {
            "dataset_sha256": dataset["dataset_sha256"],
            "records": [
                {"item_id": c["item_id"], "predicted_label": flip[c["expected_label"]], "judge_metadata": meta}
                for c in dataset["cases"]
                if c["split"] == "test"
            ],
        }
        for cfg in (None, {"min_test_samples": 10}, {"min_tpr": 0.0}):
            res = calibrate_judge.calibrate(dataset, runs, gate_config=cfg)
            self.assertEqual(res["certification_status"], "EXPLORATORY_ONLY", cfg)
            self.assertTrue(any("no accuracy threshold" in r for r in res["insufficient_reasons"]))
        res = calibrate_judge.calibrate(dataset, runs, gate_config={"min_verdict_agreement": 0.9})
        self.assertEqual(res["certification_status"], "FAILED")


class TestCompareRuns(unittest.TestCase):
    def test_gate_config_fails_on_missing_evidence(self) -> None:
        def rec(i: int, **extra: object) -> dict:
            return {"item_id": f"i{i}", "passed": True, "category": "core", **extra}

        gate = {"per_category": {"core": {"min_pass_rate": 0.9}}}
        full = {"records": [rec(i) for i in range(20)]}
        partial = {"records": [rec(i) for i in range(2)]}
        missing = {"records": [rec(i, **({"status": "MISSING"} if i > 1 else {})) for i in range(20)]}
        for base, cand in ((full, partial), (partial, full), (full, missing)):
            res = compare_runs.compare(base, cand, iterations=50, gate_config=gate)
            self.assertEqual(res["comparison_verdict"], "FAIL_GATE")
            self.assertTrue(any("missing evidence" in f for f in res["gate_failures"]))
        res = compare_runs.compare(full, full, iterations=50, gate_config=gate)
        self.assertEqual(res["gate_failures"], [])

    def test_pass_at_k_and_pass_pow_k_and_zero_success_cost(self) -> None:
        self.assertEqual(compare_runs.pass_at_k(5, 4, 2), 1.0)
        self.assertEqual(compare_runs.pass_pow_k(5, 4, 2), 0.6)
        eff = compare_runs.summarize_efficiency([
            {"item_id": "a", "passed": False, "cost_usd": 0.05, "latency_ms": 100, "tokens": 200},
            {"item_id": "b", "passed": False, "cost_usd": 0.05, "latency_ms": 300, "tokens": 400},
        ])
        self.assertIsNone(eff["cost_per_successful_task"])
        self.assertEqual(eff["cost_status"], "NO_SUCCESSFUL_TASKS")
        json.dumps(eff, allow_nan=False)

    def test_swap_pairwise_and_non_compensatory_category_gate(self) -> None:
        base = {
            "records": [
                {"item_id": f"s-{i}", "category": "security", "passed": True, "score": 3, "cost_usd": 0.02, "latency_ms": 100}
                for i in range(10)
            ] + [
                {"item_id": f"c-{i}", "category": "correctness", "passed": False, "score": 1, "cost_usd": 0.02, "latency_ms": 100}
                for i in range(10)
            ]
        }
        cand = {
            "records": [
                {"item_id": f"s-{i}", "category": "security", "passed": (i < 5), "score": 2, "cost_usd": 0.01, "latency_ms": 90}
                for i in range(10)
            ] + [
                {"item_id": f"c-{i}", "category": "correctness", "passed": True, "score": 4, "cost_usd": 0.01, "latency_ms": 90}
                for i in range(10)
            ]
        }
        pairs = [
            {"item_id": "s-0", "order_ab": "B", "order_ba": "A", "baseline_chars": 500, "candidate_chars": 510},
            {"item_id": "s-1", "order_ab": "B", "order_ba": "B", "baseline_chars": 500, "candidate_chars": 900},
        ]
        gate = {"per_category": {"security": {"min_pass_rate": 0.9, "max_regression": 0.05}}}
        res = compare_runs.compare(
            base, cand, iterations=500, seed=7, pairwise_records=pairs, max_inconsistency_rate=0.15, gate_config=gate
        )
        self.assertEqual(res["comparison_verdict"], "FAIL_GATE")
        self.assertEqual(res["pairwise"]["candidate_wins"], 1)
        self.assertEqual(res["pairwise"]["position_inconsistent"], 1)
        self.assertTrue(res["pairwise"]["inconsistency_exceeded"])
        self.assertTrue(any("security" in f for f in res["gate_failures"]))

    def test_missing_reverse_order_fails_pairwise_gate(self) -> None:
        base = {"records": [{"item_id": "x-1", "passed": True}, {"item_id": "x-2", "passed": True}]}
        cand = {"records": [{"item_id": "x-1", "passed": True}, {"item_id": "x-2", "passed": True}]}
        pairs = [{"item_id": "x-1", "order_ab": "B"}]
        res = compare_runs.compare(base, cand, iterations=100, seed=1, pairwise_records=pairs)
        self.assertEqual(res["comparison_verdict"], "FAIL_GATE")
        self.assertEqual(res["pairwise"]["missing_orders"], 1)
        self.assertTrue(any("missing reverse-order" in f for f in res["gate_failures"]))

    def test_cli_exit_codes_analysis_vs_gate_mode(self) -> None:
        import contextlib
        import io

        def runs(*passed: bool | None) -> dict:
            return {"records": [
                {"item_id": f"i-{i}", **({"status": "MISSING"} if p is None else {"passed": p})}
                for i, p in enumerate(passed)
            ]}

        ok, collapse = runs(*[True] * 12), runs(*[False] * 12)
        strict = {"per_category": {"uncategorized": {"max_regression": 0.1}}}
        # name: (baseline, candidate, gate config, analysis exit, gate exit)
        cases = {
            "win": (collapse, ok, None, 0, 0),
            "no change": (ok, ok, None, 0, 0),
            "regression": (ok, collapse, None, 0, 1),
            "descriptive only": (runs(True), runs(False), None, 0, 1),
            "candidate omits items": (ok, runs(*[True] * 6), None, 0, 1),
            "candidate items missing": (ok, runs(*[True] * 6, *[None] * 6), None, 0, 1),
            "small collapse with gate config": (runs(*[True] * 4), runs(*[False] * 4), strict, 1, 1),
            "invalid": ({"records": []}, ok, None, 1, 1),
        }
        for name, (base, cand, config, analysis, gate) in cases.items():
            with self.subTest(name), tempfile.TemporaryDirectory() as tmp:
                args = ["--iterations", "200"]
                for flag, data in (("--baseline", base), ("--candidate", cand), ("--gate-config", config)):
                    if data is not None:
                        path = Path(tmp) / f"{flag.strip('-')}.json"
                        path.write_text(json.dumps(data), encoding="utf-8")
                        args += [flag, str(path)]
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(compare_runs.main(args), analysis)
                    self.assertEqual(compare_runs.main([*args, "--mode", "gate"]), gate)


if __name__ == "__main__":
    unittest.main()
