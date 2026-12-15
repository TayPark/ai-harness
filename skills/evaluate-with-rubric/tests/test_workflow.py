from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
from common import evaluate_report, load_json, make_packet, packet_errors, packet_snapshot_matches, validate_rubric  # noqa: E402

SKILL = SCRIPTS.parent
DEFAULT_RUBRIC = load_json(SKILL / "rubrics" / "default.json")
FIXED_TIME = "2026-01-02T03:04:05Z"


def make_report(packet: dict, *, optional_na: bool = False) -> dict:
    spec = packet["rubric"]["target_types"][packet["target_type"]]
    ref = packet["evidence"][0]["id"]
    dimensions = []
    passed = 0
    for rule in spec["dimensions"]:
        if optional_na and rule["applicability"] == "optional":
            dimensions.append({
                "id": rule["id"], "status": "NOT_APPLICABLE",
                "evidence_refs": [], "rationale": "Not in the stated task scope.",
            })
        else:
            passed += 1
            dimensions.append({
                "id": rule["id"], "status": "PASS",
                "evidence_refs": [ref], "rationale": "The cited target evidence meets pass_boundary.",
            })
    conditions = [{
        "id": rule["id"], "status": "CLEAR", "evidence_refs": [ref],
        "rationale": "The cited target evidence satisfies clear_boundary.",
    } for rule in spec["critical_conditions"]]
    report = {
        "packet_id": packet["packet_id"],
        "rubric_version": packet["rubric"]["version"],
        "target_type": packet["target_type"],
        "dimensions": dimensions,
        "critical_conditions": conditions,
        "summary": {
            "passed_count": passed,
            "failed_blocking_count": 0,
            "failed_advisory_count": 0,
            "decision": "PASS",
        },
    }
    return report


class WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.target = self.root / "sample.py"
        self.target.write_text("def answer():\n    return 42\n", encoding="utf-8")
        self.packet = make_packet(self.target, "code", "Review answer()", DEFAULT_RUBRIC, FIXED_TIME)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_default_rubric_is_valid_and_weights_sum(self) -> None:
        self.assertEqual([], validate_rubric(DEFAULT_RUBRIC))
        self.assertEqual([], packet_errors(self.packet))

    def test_packet_is_deterministic_for_same_timestamp_and_target(self) -> None:
        repeated = make_packet(self.target, "code", "Review answer()", DEFAULT_RUBRIC, FIXED_TIME)
        self.assertEqual(self.packet, repeated)

    def test_redacts_known_secrets_and_email(self) -> None:
        self.target.write_text('api_key = "sk_live_value"\nowner = "person@example.com"\n', encoding="utf-8")
        packet = make_packet(self.target, "code", "Review file", DEFAULT_RUBRIC, FIXED_TIME)
        content = packet["evidence"][0]["content"]
        self.assertNotIn("sk_live_value", content)
        self.assertNotIn("person@example.com", content)
        self.assertIn("[REDACTED_SECRET]", content)
        self.assertIn("[REDACTED_EMAIL]", content)

    def test_secret_named_file_is_omitted_but_hash_tracked(self) -> None:
        target_dir = self.root / "tree"
        target_dir.mkdir()
        (target_dir / "main.py").write_text("print('ok')\n", encoding="utf-8")
        secret = target_dir / ".env"
        secret.write_text("API_KEY=hidden\n", encoding="utf-8")
        packet = make_packet(target_dir, "code", "Review source", DEFAULT_RUBRIC, FIXED_TIME)
        item = next(item for item in packet["evidence"] if item["path"] == ".env")
        self.assertEqual("OMITTED", item["content_status"])
        self.assertEqual("sensitive_filename", item["omission_reason"])
        self.assertIsNotNone(item["sha256"])
        self.assertIsNone(item["content"])

    def test_binary_and_binary_secret_files_are_omitted_without_crashing(self) -> None:
        target_dir = self.root / "binary_tree"
        target_dir.mkdir()
        (target_dir / "main.py").write_text("print('ok')\n", encoding="utf-8")
        png = target_dir / "logo.png"
        png.write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff\xfe\xfd")
        p12 = target_dir / "cert.p12"
        p12.write_bytes(b"\x30\x82\xff\xfe")
        packet = make_packet(target_dir, "code", "Review mixed files", DEFAULT_RUBRIC, FIXED_TIME)
        self.assertEqual([], packet_errors(packet))
        self.assertTrue(packet_snapshot_matches(packet, target_dir))

        png_item = next(item for item in packet["evidence"] if item["path"] == "logo.png")
        self.assertEqual("OMITTED", png_item["content_status"])
        self.assertEqual("not_utf8_text", png_item["omission_reason"])
        self.assertEqual("NON_UTF8", png_item["inspection"]["content_type"])
        self.assertEqual(12, png_item["size_bytes"])
        self.assertIsNotNone(png_item["sha256"])
        self.assertIsNone(png_item["content"])

        p12_item = next(item for item in packet["evidence"] if item["path"] == "cert.p12")
        self.assertEqual("OMITTED", p12_item["content_status"])
        self.assertEqual("sensitive_filename", p12_item["omission_reason"])
        self.assertEqual("OMITTED_BY_FILENAME_POLICY", p12_item["inspection"]["content_type"])
        self.assertEqual(4, p12_item["size_bytes"])
        self.assertIsNotNone(p12_item["sha256"])
        self.assertIsNone(p12_item["content"])

        png.write_bytes(b"\x89PNG\r\n\x1a\n\x00\xff\xfe\xfc")
        self.assertFalse(packet_snapshot_matches(packet, target_dir))

    def test_symlink_retargeting_makes_packet_stale(self) -> None:
        target_dir = self.root / "links"
        target_dir.mkdir()
        (target_dir / "source.py").write_text("print('ok')\n", encoding="utf-8")
        link = target_dir / "link.py"
        link.symlink_to("source.py")
        packet = make_packet(target_dir, "code", "Review source", DEFAULT_RUBRIC, FIXED_TIME)
        entry = next(item for item in packet["evidence"] if item["path"] == "link.py")
        self.assertEqual("symbolic_link", entry["omission_reason"])
        self.assertIsNotNone(entry["sha256"])
        link.unlink()
        link.symlink_to("./source.py")
        self.assertFalse(packet_snapshot_matches(packet, target_dir))

    def test_report_accepts_optional_not_applicable_dimension(self) -> None:
        report = make_report(self.packet, optional_na=True)
        errors, counts, decision = evaluate_report(self.packet, report)
        self.assertEqual([], errors)
        self.assertEqual({"passed_count": 4, "failed_blocking_count": 0, "failed_advisory_count": 0}, counts)
        self.assertEqual("PASS", decision)

    def test_blocking_fail_blocks_pass_while_advisory_fail_allows_pass(self) -> None:
        report = make_report(self.packet)
        # maintainability is ADVISORY
        for dim in report["dimensions"]:
            if dim["id"] == "maintainability":
                dim["status"] = "FAIL"
        report["summary"].update(passed_count=4, failed_blocking_count=0, failed_advisory_count=1, decision="PASS")
        errors, counts, decision = evaluate_report(self.packet, report)
        self.assertEqual([], errors)
        self.assertEqual({"passed_count": 4, "failed_blocking_count": 0, "failed_advisory_count": 1}, counts)
        self.assertEqual("PASS", decision)

        # correctness is BLOCKING
        report["dimensions"][0]["status"] = "FAIL"
        report["summary"].update(passed_count=3, failed_blocking_count=1, failed_advisory_count=1, decision="FAIL")
        errors, counts, decision = evaluate_report(self.packet, report)
        self.assertEqual([], errors)
        self.assertEqual({"passed_count": 3, "failed_blocking_count": 1, "failed_advisory_count": 1}, counts)
        self.assertEqual("FAIL", decision)

        report["summary"]["decision"] = "PASS"
        errors, _, _ = evaluate_report(self.packet, report)
        self.assertTrue(any("locally calculated FAIL" in error for error in errors))

    def test_alignment_slices_enforce_numbered_stage_consistency(self) -> None:
        report = make_report(self.packet)
        ref = self.packet["evidence"][0]["id"]
        report["alignment_slices"] = [
            {
                "slice_id": "01",
                "stage_refs": ["REQ-01", "PLAN-01", "IMPL-01"],
                "status": "PASS",
                "evidence_refs": [ref],
                "rationale": "REQ-01 aligns with PLAN-01 and IMPL-01.",
            }
        ]
        errors, _, decision = evaluate_report(self.packet, report)
        self.assertEqual([], errors)
        self.assertEqual("PASS", decision)

        # Mismatched number inside slice_id 01 is rejected
        report["alignment_slices"][0]["stage_refs"] = ["REQ-01", "PLAN-02"]
        errors, _, _ = evaluate_report(self.packet, report)
        self.assertTrue(any("does not match slice number 01" in error for error in errors))

        # Failed alignment slice forces FAIL
        report["alignment_slices"][0]["stage_refs"] = ["REQ-01", "PLAN-01", "IMPL-01"]
        report["alignment_slices"][0]["status"] = "FAIL"
        report["summary"]["decision"] = "FAIL"
        errors, _, decision = evaluate_report(self.packet, report)
        self.assertEqual([], errors)
        self.assertEqual("FAIL", decision)

    def test_missing_or_unknown_evidence_reference_is_rejected(self) -> None:
        report = make_report(self.packet)
        report["dimensions"][0]["evidence_refs"] = ["E9999"]
        errors, _, _ = evaluate_report(self.packet, report)
        self.assertTrue(any("unknown evidence" in error for error in errors))

    def test_malformed_report_ids_are_rejected_without_crashing(self) -> None:
        report = make_report(self.packet)
        report["dimensions"][0]["id"] = []
        errors, _, _ = evaluate_report(self.packet, report)
        self.assertTrue(any("invalid report dimension id" in error for error in errors))

    def test_required_dimension_cannot_be_not_applicable(self) -> None:
        report = make_report(self.packet)
        report["dimensions"][0].update(status="NOT_APPLICABLE", evidence_refs=[])
        errors, _, _ = evaluate_report(self.packet, report)
        self.assertTrue(any("required dimension" in error for error in errors))

    def test_invalid_dimension_status_is_rejected(self) -> None:
        report = make_report(self.packet)
        report["dimensions"][0]["status"] = "SCORED"
        errors, _, _ = evaluate_report(self.packet, report)
        self.assertTrue(any("invalid status" in error for error in errors))

    def test_false_pass_over_triggered_critical_condition_is_rejected(self) -> None:
        report = make_report(self.packet)
        report["critical_conditions"][0]["status"] = "TRIGGERED"
        errors, _, decision = evaluate_report(self.packet, report)
        self.assertEqual("FAIL", decision)
        self.assertTrue(any("decision must equal locally calculated FAIL" in error for error in errors))

    def test_insufficient_required_evidence_cannot_pass(self) -> None:
        report = make_report(self.packet)
        report["dimensions"][0].update(
            status="INSUFFICIENT_EVIDENCE", evidence_refs=[],
            rationale="The packet does not contain the needed check result.",
        )
        report["summary"].update(passed_count=4, decision="INCONCLUSIVE")
        errors, counts, decision = evaluate_report(self.packet, report)
        self.assertEqual([], errors)
        self.assertEqual({"passed_count": 4, "failed_blocking_count": 0, "failed_advisory_count": 0}, counts)
        self.assertEqual("INCONCLUSIVE", decision)

    def test_target_change_makes_packet_stale(self) -> None:
        self.target.write_text("def answer():\n    return 0\n", encoding="utf-8")
        self.assertFalse(packet_snapshot_matches(self.packet, self.target))

    def test_bad_packet_hash_is_rejected(self) -> None:
        self.packet["evidence"][0]["content"] = "changed"
        self.assertTrue(any("packet id" in error for error in packet_errors(self.packet)))

    def test_missing_rubric_boundary_is_rejected(self) -> None:
        rubric = json.loads(json.dumps(DEFAULT_RUBRIC))
        rubric["target_types"]["code"]["dimensions"][0]["pass_boundary"] = ""
        self.assertTrue(any("pass_boundary" in error for error in validate_rubric(rubric)))

    def test_duplicate_json_keys_are_rejected(self) -> None:
        path = self.root / "duplicate.json"
        path.write_text('{"decision":"PASS","decision":"FAIL"}', encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
            load_json(path)

    def test_cli_packet_and_report_round_trip(self) -> None:
        packet_path = self.root / "packet.json"
        report_path = self.root / "report.json"
        create = subprocess.run([
            sys.executable, str(SKILL / "scripts" / "create_packet.py"),
            "--target", str(self.target), "--target-type", "code", "--task", "Review answer()",
            "--output", str(packet_path), "--collected-at", FIXED_TIME,
        ], capture_output=True, text=True, check=False)
        self.assertEqual(0, create.returncode, create.stderr)
        packet = load_json(packet_path)
        report_path.write_text(json.dumps(make_report(packet)), encoding="utf-8")
        validate = subprocess.run([
            sys.executable, str(SKILL / "scripts" / "validate_report.py"),
            "--packet", str(packet_path), "--report", str(report_path), "--target", str(self.target),
        ], capture_output=True, text=True, check=False)
        self.assertEqual(0, validate.returncode, validate.stdout + validate.stderr)
        self.assertEqual({
            "validation_status": "VALID",
            "decision": "PASS",
            "counts": {"passed_count": 5, "failed_blocking_count": 0, "failed_advisory_count": 0},
            "errors": [],
        }, json.loads(validate.stdout))

    def test_cli_strict_pass_exits_nonzero_for_non_pass_decisions(self) -> None:
        packet_path = self.root / "packet.json"
        report_path = self.root / "report.json"
        packet_path.write_text(json.dumps(self.packet), encoding="utf-8")

        def run_validate(*, strict_pass: bool) -> subprocess.CompletedProcess[str]:
            cmd = [
                sys.executable, str(SKILL / "scripts" / "validate_report.py"),
                "--packet", str(packet_path), "--report", str(report_path), "--target", str(self.target),
            ]
            if strict_pass:
                cmd.append("--strict-pass")
            return subprocess.run(cmd, capture_output=True, text=True, check=False)

        pass_report = make_report(self.packet)
        report_path.write_text(json.dumps(pass_report), encoding="utf-8")
        res_pass = run_validate(strict_pass=True)
        self.assertEqual(0, res_pass.returncode, res_pass.stdout + res_pass.stderr)
        self.assertEqual("PASS", json.loads(res_pass.stdout)["decision"])

        fail_report = make_report(self.packet)
        fail_report["dimensions"][0]["status"] = "FAIL"
        fail_report["summary"].update(passed_count=4, failed_blocking_count=1, decision="FAIL")
        report_path.write_text(json.dumps(fail_report), encoding="utf-8")
        res_fail_default = run_validate(strict_pass=False)
        self.assertEqual(0, res_fail_default.returncode, res_fail_default.stdout + res_fail_default.stderr)
        res_fail_strict = run_validate(strict_pass=True)
        self.assertEqual(1, res_fail_strict.returncode, res_fail_strict.stdout + res_fail_strict.stderr)
        self.assertEqual("FAIL", json.loads(res_fail_strict.stdout)["decision"])

        inconclusive_report = make_report(self.packet)
        inconclusive_report["dimensions"][0].update(
            status="INSUFFICIENT_EVIDENCE", evidence_refs=[],
            rationale="The packet does not contain the needed check result.",
        )
        inconclusive_report["summary"].update(passed_count=4, decision="INCONCLUSIVE")
        report_path.write_text(json.dumps(inconclusive_report), encoding="utf-8")
        res_inc_default = run_validate(strict_pass=False)
        self.assertEqual(0, res_inc_default.returncode, res_inc_default.stdout + res_inc_default.stderr)
        res_inc_strict = run_validate(strict_pass=True)
        self.assertEqual(1, res_inc_strict.returncode, res_inc_strict.stdout + res_inc_strict.stderr)
        self.assertEqual("INCONCLUSIVE", json.loads(res_inc_strict.stdout)["decision"])


if __name__ == "__main__":
    unittest.main()
