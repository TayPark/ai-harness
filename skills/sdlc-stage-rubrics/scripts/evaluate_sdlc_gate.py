#!/usr/bin/env python3
"""Evaluate normative binary T1-T3 SDLC stage gates against rubrics/sdlc-stages.json."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

SKILL_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_RUBRIC_PATH = SKILL_ROOT / "rubrics" / "sdlc-stages.json"

VALID_RISK_TIERS = ("T1", "T2", "T3")

STAGE_ID_ALIASES = {
    "requirement": {
        "R1": "r1_problem_outcomes_scope",
        "R2": "r2_behavioral_acceptance_criteria",
        "R3": "r3_nfr_data_compatibility",
        "R4": "r4_feasibility_dependencies",
        "R5": "r5_security_privacy_safety",
        "R6": "r6_traceability_change_control",
        "R7": "r7_delivery_cost_operational_constraints",
        "R-HF01": "r_hf01_incompatible_outcomes",
        "R-HF02": "r_hf02_unbounded_privileged_authority",
        "R-HF03": "r_hf03_security_privacy_legal_violation",
        "R-HF04": "r_hf04_infeasible_critical_dependency",
    },
    "implementation": {
        "I1": "i1_requirement_conformance_scope",
        "I2": "i2_architecture_maintainability_diagnostics",
        "I3": "i3_correctness_failure_handling",
        "I4": "i4_security_privacy_dependencies",
        "I5": "i5_tests_anti_suppression_build",
        "I6": "i6_deployment_migration_recovery",
        "I7": "i7_reviewability_handoff",
        "I-HF01": "i_hf01_critical_requirement_violation",
        "I-HF02": "i_hf02_data_loss_or_corruption",
        "I-HF03": "i_hf03_critical_vuln_or_secret_exposure",
        "I-HF04": "i_hf04_build_or_ci_failure",
        "I-HF05": "i_hf05_unprotected_irreversible_migration",
        "I-HF06": "i_hf06_unauthorized_test_suppression",
    },
    "verification": {
        "V1": "v1_coverage_oracle_validity",
        "V2": "v2_functional_integration_compatibility",
        "V3": "v3_performance_resilience_data_quality",
        "V4": "v4_security_abuse_resistance",
        "V5": "v5_test_independence_reliability",
        "V6": "v6_artifact_provenance_config_parity",
        "V7": "v7_defect_disposition_preflight_signoff",
        "V-HF01": "v_hf01_critical_acceptance_test_failure",
        "V-HF02": "v_hf02_unresolved_blocking_security_defect",
        "V-HF03": "v_hf03_mandatory_nfr_integrity_violation",
        "V-HF04": "v_hf04_mismatched_artifact_or_config",
        "V-HF05": "v_hf05_evidence_fabrication_or_retry_mask",
    },
    "operation": {
        "O1": "o1_reliability_slo_dora_health",
        "O2": "o2_observability_alert_effectiveness",
        "O3": "o3_incident_response_recovery",
        "O4": "o4_deployment_safety_drift_dr",
        "O5": "o5_continuous_security_compliance",
        "O6": "o6_capacity_cost_degradation",
        "O7": "o7_learning_corrective_closure",
        "O-HF01": "o_hf01_uncontained_critical_incident",
        "O-HF02": "o_hf02_ineffective_recovery_capability",
        "O-HF03": "o_hf03_uncontained_integrity_privacy_breach",
        "O-HF04": "o_hf04_error_budget_freeze_violation",
        "O-HF05": "o_hf05_operational_telemetry_manipulation",
    },
}

CRITICAL_DIMENSIONS: dict[str, set[str]] = {
    "requirement": {
        "r2_behavioral_acceptance_criteria",
        "r3_nfr_data_compatibility",
        "r5_security_privacy_safety",
    },
    "implementation": {
        "i1_requirement_conformance_scope",
        "i3_correctness_failure_handling",
        "i4_security_privacy_dependencies",
        "i5_tests_anti_suppression_build",
    },
    "verification": {
        "v1_coverage_oracle_validity",
        "v2_functional_integration_compatibility",
        "v4_security_abuse_resistance",
        "v5_test_independence_reliability",
        "v6_artifact_provenance_config_parity",
    },
    "operation": {
        "o1_reliability_slo_dora_health",
        "o2_observability_alert_effectiveness",
        "o3_incident_response_recovery",
        "o4_deployment_safety_drift_dr",
        "o5_continuous_security_compliance",
    },
}

# T2 Standard adds core operational/engineering dimensions as blocking; only advisory tail dims remain non-blocking.
T2_ADVISORY_ONLY_DIMS: dict[str, set[str]] = {
    "requirement": {"r7_delivery_cost_operational_constraints"},
    "implementation": {"i7_reviewability_handoff"},
    "verification": set(),  # All V1-V7 are blocking at T2 Verification.
    "operation": {"o7_learning_corrective_closure"},
}

OPERATION_OBSERVATION_ONLY_DIMS = {
    "o1_reliability_slo_dora_health",
    "o6_capacity_cost_degradation",
    "o7_learning_corrective_closure",
}
CONDITIONAL_OPTIONAL_DIMS = {
    "i6_deployment_migration_recovery",
    "o4_deployment_safety_drift_dr",
}
STAGE_PROFILE_DIGITS = {
    "requirement": "1234",
    "implementation": "2",
    "verification": "3",
    "operation": "4",
}
_PROFILE_SUB_RE = r"(?:[.:][A-Za-z0-9][A-Za-z0-9._-]{0,63})?"
_V7_WAIVER_ID_RE = re.compile(r"^V7:[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
_STAGE_REF_RE = re.compile(r"^(REQ|PLAN|IMPL|VER|OP|SEC)-([0-9]{2,})$")

VALID_DIM_STATUSES = {"PASS", "FAIL", "NOT_APPLICABLE", "INSUFFICIENT_EVIDENCE"}
VALID_GATE_STATUSES = {"CLEAR", "TRIGGERED", "UNKNOWN", "INSUFFICIENT_EVIDENCE", "NOT_APPLICABLE"}


def load_json_strict(path: Path) -> Any:
    def no_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for key, value in pairs:
            if key in out:
                raise ValueError(f"duplicate JSON key: {key}")
            out[key] = value
        return out

    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=no_dups)


def _nonempty_string(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _canonical_id(value: Any, aliases: dict[str, str]) -> str | None:
    return aliases.get(value, value) if _nonempty_string(value) else None


def _is_blocking_for_tier(stage: str, risk_tier: str, dim_id: str) -> bool:
    if risk_tier == "T3":
        return True
    if risk_tier == "T2":
        return dim_id not in T2_ADVISORY_ONLY_DIMS[stage]
    return dim_id in CRITICAL_DIMENSIONS[stage]


def _validate_evidence_refs(
    item: dict[str, Any], label: str, registry: set[str] | None, errors: list[str]
) -> list[str]:
    primary_key = "evidence_ids" if "evidence_ids" in item else "evidence_refs"
    primary_refs = []
    if registry is None and "evidence_refs" not in item:
        errors.append(f"{label} requires evidence_refs in an overlay report")
    for key in ("evidence_ids", "evidence_refs"):
        if key not in item:
            continue
        refs = item[key]
        if not isinstance(refs, list) or not all(_nonempty_string(ref) for ref in refs):
            errors.append(f"{label} {key} must be a list of non-empty strings")
            continue
        if registry is not None:
            unknown_refs = [ref for ref in refs if ref not in registry]
            if unknown_refs:
                errors.append(f"{label} {key} references unknown evidence IDs: {unknown_refs}")
        if key == primary_key:
            primary_refs = refs
    return primary_refs


def _extract_evidence_ids(records: Any, errors: list[str]) -> set[str]:
    ids: set[str] = set()
    if not isinstance(records, list) or not records:
        errors.append("evidence_records must be a non-empty list")
        return ids
    for index, entry in enumerate(records):
        evidence_id = entry.get("evidence_id") if isinstance(entry, dict) else None
        if not _nonempty_string(evidence_id):
            errors.append(f"evidence_records[{index}] must be an object with a non-empty evidence_id")
        elif evidence_id in ids:
            errors.append(f"duplicate evidence_id: {evidence_id}")
        else:
            ids.add(evidence_id)
    return ids


def _aware_datetime(value: str | datetime) -> datetime:
    if isinstance(value, str):
        if value.endswith("Z"):
            value = value[:-1] + "+00:00"
        value = datetime.fromisoformat(value)
    if not isinstance(value, datetime) or value.utcoffset() is None:
        raise ValueError("expected a timezone-aware datetime")
    return value


def _classify_exception_target(
    raw_target: Any,
    stage: str,
    aliases: dict[str, str],
    conditional_targets: set[str],
) -> tuple[str | None, str | None]:
    if not isinstance(raw_target, str) or not raw_target or raw_target != raw_target.strip():
        return None, None
    canonical = aliases.get(raw_target, raw_target)
    if canonical in conditional_targets:
        return "conditional_optional", canonical
    if stage == "verification" and (
        canonical == "v7_defect_disposition_preflight_signoff" or _V7_WAIVER_ID_RE.fullmatch(raw_target)
    ):
        return "v7_waiver", raw_target
    stage_digits = STAGE_PROFILE_DIGITS.get(stage)
    if stage_digits and re.fullmatch(rf"[ADS][{stage_digits}]{_PROFILE_SUB_RE}", raw_target):
        return "profile_exclusion", raw_target
    return None, None


def _approved_exception_targets(
    exceptions: Any,
    stage: str,
    aliases: dict[str, str],
    conditional_targets: set[str],
    now: datetime | None,
    errors: list[str],
) -> set[str]:
    targets: set[str] = set()
    if not isinstance(exceptions, list):
        errors.append("exceptions must be a list")
        return targets
    for index, exc in enumerate(exceptions):
        label = f"exceptions[{index}]"
        if not isinstance(exc, dict):
            errors.append(f"{label} must be an object")
            continue
        kind, target = _classify_exception_target(
            exc.get("target_id"), stage, aliases, conditional_targets
        )
        if kind is None:
            errors.append(
                f"{label}.target_id must identify a conditional-optional dimension, "
                f"stage-valid profile exclusion, or Verification V7 waiver for stage {stage}"
            )
        approved = _nonempty_string(exc.get("approved_by"))
        if not approved:
            errors.append(f"{label}.approved_by must be a non-empty string")
        expires_at = exc.get("expires_at")
        try:
            if not isinstance(expires_at, str):
                raise ValueError("expected a timestamp string")
            expires = _aware_datetime(expires_at)
        except ValueError:
            errors.append(f"{label}.expires_at must be a timezone-aware ISO-8601 timestamp")
            continue
        if kind == "conditional_optional":
            if target is not None and approved and now is not None and expires > now:
                targets.add(target)
        elif kind in ("v7_waiver", "profile_exclusion"):
            if now is not None and expires <= now:
                errors.append(f"{label}.expires_at is expired for {exc.get('target_id')}")
    return targets


def _validate_alignment_slices(
    slices: Any,
    registry: set[str] | None,
    errors: list[str],
) -> tuple[list[str], list[str]]:
    failed: list[str] = []
    incomplete: list[str] = []
    if not isinstance(slices, list):
        errors.append("alignment_slices must be a list")
        return failed, incomplete
    seen: set[str] = set()
    for entry in slices:
        if not isinstance(entry, dict):
            errors.append("each alignment_slices entry must be an object")
            continue
        slice_id = entry.get("slice_id")
        if not isinstance(slice_id, str) or not re.fullmatch(r"[0-9]{2,}", slice_id) or slice_id in seen:
            errors.append(f"invalid or duplicate alignment slice_id: {slice_id}")
            continue
        seen.add(slice_id)
        stage_refs = entry.get("stage_refs")
        if not isinstance(stage_refs, list) or len(stage_refs) < 2 or len(stage_refs) != len(set(stage_refs)):
            errors.append(f"alignment slice {slice_id} stage_refs must contain at least 2 unique stage references")
        else:
            for ref in stage_refs:
                match = _STAGE_REF_RE.fullmatch(ref) if isinstance(ref, str) else None
                if not match:
                    errors.append(f"alignment slice {slice_id} has invalid stage_ref: {ref}")
                elif match.group(2) != slice_id:
                    errors.append(f"alignment slice {slice_id} stage_ref {ref} does not match slice number {slice_id}")
        refs = _validate_evidence_refs(entry, f"alignment_slice {slice_id}", registry, errors)
        status = entry.get("status")
        if status == "PASS":
            if not refs:
                errors.append(f"alignment_slice {slice_id} PASS must cite evidence")
        elif status == "FAIL":
            if not refs:
                errors.append(f"alignment_slice {slice_id} FAIL must cite evidence")
            failed.append(slice_id)
        elif status == "INSUFFICIENT_EVIDENCE":
            incomplete.append(slice_id)
        else:
            errors.append(f"alignment_slice {slice_id} has invalid status: {status}")
    return failed, incomplete


def evaluate_sdlc_report(
    report: dict[str, Any],
    rubric: dict[str, Any],
    *,
    stage_override: str | None = None,
    risk_tier_override: str | None = None,
    stale_override: bool | None = None,
    observation_complete_override: bool | None = None,
    human_signoff_override: bool | None = None,
    stateless_exemption_override: bool = False,
    now: str | datetime | None = None,
) -> dict[str, Any]:
    """Compute normative binary T1-T3 SDLC stage decision and contract errors."""
    errors: list[str] = []
    reasons: list[str] = []

    stage = stage_override or report.get("stage") or report.get("target_type")
    if stage not in rubric.get("target_types", {}):
        return {
            "validation_status": "INVALID",
            "decision": None,
            "stage": stage,
            "risk_tier": risk_tier_override or report.get("risk_tier"),
            "counts": None,
            "reasons": [],
            "errors": [f"unsupported or missing SDLC stage: {stage}"],
        }

    risk_tier = risk_tier_override or report.get("risk_tier")
    if risk_tier not in VALID_RISK_TIERS:
        return {
            "validation_status": "INVALID",
            "decision": None,
            "stage": stage,
            "risk_tier": risk_tier,
            "counts": None,
            "reasons": [],
            "errors": [f"risk_tier must be one of T1, T2, T3; got {risk_tier!r}"],
        }

    stage_spec = rubric["target_types"][stage]
    expected_dims = {d["id"]: d for d in stage_spec["dimensions"]}
    expected_hfs = {c["id"]: c for c in stage_spec["critical_conditions"]}
    aliases = STAGE_ID_ALIASES[stage]

    stale = bool(stale_override if stale_override is not None else report.get("stale", False))
    obs_complete = (
        observation_complete_override
        if observation_complete_override is not None
        else report.get("observation_window_complete", stage != "operation")
    )
    if not isinstance(obs_complete, bool):
        errors.append("observation_window_complete must be a boolean")
        obs_complete = True

    human_signoff = (
        human_signoff_override
        if human_signoff_override is not None
        else report.get("human_signoff")
    )
    if human_signoff is not None and not isinstance(human_signoff, bool):
        errors.append("human_signoff must be a boolean when provided")
        human_signoff = None

    try:
        now_dt = datetime.now(timezone.utc) if now is None else _aware_datetime(now)
    except ValueError:
        errors.append("now must be a timezone-aware ISO-8601 timestamp or datetime")
        now_dt = None

    exceptions = report.get("exceptions", [])
    exception_targets = _approved_exception_targets(
        exceptions, stage, aliases, CONDITIONAL_OPTIONAL_DIMS.intersection(expected_dims), now_dt, errors
    )

    raw_dims = report.get("dimensions")
    if not isinstance(raw_dims, list):
        errors.append("dimensions must be a list")
        raw_dims = []

    raw_hfs = report.get("critical_conditions")
    if not isinstance(raw_hfs, list):
        errors.append("critical_conditions must be a list")
        raw_hfs = []

    requires_evidence_records = (
        risk_tier == "T3"
        or "schema_version" in report
        or "evidence_records" in report
        or any(isinstance(entry, dict) and "evidence_ids" in entry for entry in raw_dims + raw_hfs)
    )
    evidence_registry = (
        _extract_evidence_ids(report.get("evidence_records"), errors) if requires_evidence_records else None
    )
    overlay_exemption = stateless_exemption_override and not requires_evidence_records and not exceptions

    seen_dims: set[str] = set()
    dim_by_id: dict[str, dict[str, Any]] = {}
    for entry in raw_dims:
        if not isinstance(entry, dict):
            errors.append("each dimension entry must be an object")
            continue
        ident = _canonical_id(entry.get("id"), aliases)
        if ident not in expected_dims:
            errors.append(f"unknown dimension id for stage {stage}: {entry.get('id')}")
            continue
        if ident in seen_dims:
            errors.append(f"duplicate dimension id: {ident}")
            continue
        seen_dims.add(ident)
        dim_by_id[ident] = entry

    missing_dims = sorted(set(expected_dims) - seen_dims)
    if missing_dims:
        errors.append(f"missing dimensions for stage {stage}: {missing_dims}")

    seen_hfs: set[str] = set()
    hf_by_id: dict[str, dict[str, Any]] = {}
    for entry in raw_hfs:
        if not isinstance(entry, dict):
            errors.append("each critical_condition entry must be an object")
            continue
        ident = _canonical_id(entry.get("id"), aliases)
        if ident not in expected_hfs:
            errors.append(f"unknown critical_condition id for stage {stage}: {entry.get('id')}")
            continue
        if ident in seen_hfs:
            errors.append(f"duplicate critical_condition id: {ident}")
            continue
        seen_hfs.add(ident)
        hf_by_id[ident] = entry

    missing_hfs = sorted(set(expected_hfs) - seen_hfs)
    if missing_hfs:
        errors.append(f"missing critical_conditions for stage {stage}: {missing_hfs}")

    passed_count = 0
    blocking_failures: list[str] = []
    advisory_failures: list[str] = []
    non_obs_incomplete: list[str] = []
    obs_incomplete: list[str] = []

    for ident in expected_dims:
        entry = dim_by_id.get(ident)
        if entry is None:
            continue
        status = entry.get("status")
        refs = _validate_evidence_refs(entry, f"dimension {ident}", evidence_registry, errors)
        if not isinstance(status, str) or status not in VALID_DIM_STATUSES:
            errors.append(f"dimension {ident} has invalid status: {status}")
            continue

        is_blocking = _is_blocking_for_tier(stage, risk_tier, ident)
        is_conditional = ident in CONDITIONAL_OPTIONAL_DIMS

        if status == "NOT_APPLICABLE":
            if not is_conditional:
                errors.append(f"mandatory dimension {ident} cannot be NOT_APPLICABLE")
                continue
            if not overlay_exemption and ident not in exception_targets:
                errors.append(
                    f"conditional_optional dimension {ident} marked NOT_APPLICABLE without an active approved exception"
                )
            continue

        if status == "PASS":
            if not refs:
                errors.append(f"passing dimension {ident} must cite at least one evidence ID")
            passed_count += 1
        elif status == "FAIL":
            if not refs:
                errors.append(f"failing dimension {ident} must cite at least one evidence ID")
            if is_blocking:
                blocking_failures.append(f"{ident} ({risk_tier} blocking)")
            else:
                advisory_failures.append(f"{ident} ({risk_tier} advisory)")
        elif status == "INSUFFICIENT_EVIDENCE":
            if stage == "operation" and not obs_complete and ident in OPERATION_OBSERVATION_ONLY_DIMS:
                obs_incomplete.append(ident)
            else:
                non_obs_incomplete.append(ident)

    triggered_hfs: list[str] = []
    unknown_non_obs_hfs: list[str] = []
    for ident, spec in expected_hfs.items():
        entry = hf_by_id.get(ident)
        if entry is None:
            continue
        status = entry.get("status")
        refs = _validate_evidence_refs(entry, f"critical_condition {ident}", evidence_registry, errors)
        if not isinstance(status, str) or status not in VALID_GATE_STATUSES:
            errors.append(f"critical_condition {ident} has invalid status: {status}")
            continue
        if status == "TRIGGERED":
            if not refs:
                errors.append(f"triggered critical_condition {ident} must cite evidence")
            triggered_hfs.append(ident)
        elif status == "CLEAR":
            if not refs:
                errors.append(f"clear critical_condition {ident} must cite evidence")
        elif status in ("UNKNOWN", "INSUFFICIENT_EVIDENCE"):
            unknown_non_obs_hfs.append(ident)
        elif status == "NOT_APPLICABLE":
            if spec["applicability"] != "optional":
                errors.append(f"required critical_condition {ident} cannot be NOT_APPLICABLE")

    failed_slices: list[str] = []
    incomplete_slices: list[str] = []
    if "alignment_slices" in report:
        failed_slices, incomplete_slices = _validate_alignment_slices(
            report.get("alignment_slices"), evidence_registry, errors
        )

    if errors:
        return {
            "validation_status": "INVALID",
            "decision": None,
            "stage": stage,
            "risk_tier": risk_tier,
            "counts": None,
            "reasons": [],
            "errors": errors,
        }

    counts = {
        "passed_count": passed_count,
        "failed_blocking_count": len(blocking_failures),
        "failed_advisory_count": len(advisory_failures),
    }

    # Strict binary verdict precedence:
    # STALE > FAIL (hard-fail / tier-blocking dimension FAIL / alignment_slice FAIL)
    # > INCONCLUSIVE (non-observation mandatory evidence / unknown critical gate / incomplete alignment_slice)
    # > PENDING_OBSERVATION (operation observation window incomplete while pre-window controls pass)
    # > INCONCLUSIVE (T3 missing human_signoff=true)
    # > PASS
    if stale:
        decision = "STALE"
        reasons.append("subject or evidence invalidated by upstream/artifact change")
    elif triggered_hfs or blocking_failures or failed_slices:
        decision = "FAIL"
        if triggered_hfs:
            reasons.append(f"triggered hard-fail(s): {', '.join(triggered_hfs)}")
        if blocking_failures:
            reasons.append(f"blocking dimension failure(s): {'; '.join(blocking_failures)}")
        if failed_slices:
            reasons.append(f"failed alignment slice(s): {', '.join(failed_slices)}")
    elif non_obs_incomplete or unknown_non_obs_hfs or incomplete_slices:
        decision = "INCONCLUSIVE"
        if non_obs_incomplete:
            reasons.append(f"missing non-observation mandatory evidence: {', '.join(non_obs_incomplete)}")
        if unknown_non_obs_hfs:
            reasons.append(f"unknown critical condition(s): {', '.join(unknown_non_obs_hfs)}")
        if incomplete_slices:
            reasons.append(f"incomplete alignment slice(s): {', '.join(incomplete_slices)}")
    elif stage == "operation" and not obs_complete:
        decision = "PENDING_OBSERVATION"
        reasons.append(
            "operation observation window or representative exposure incomplete while pre-window baseline controls (O2-O5) pass"
        )
    elif risk_tier == "T3" and human_signoff is not True:
        decision = "INCONCLUSIVE"
        reasons.append("T3 High risk tier requires independent human_signoff=true before PASS")
    elif passed_count == 0 and not advisory_failures:
        decision = "INCONCLUSIVE"
        reasons.append("no applicable dimensions were evaluated")
    else:
        decision = "PASS"
        if advisory_failures:
            reasons.append(
                f"all {risk_tier} {stage} blocking dimensions and hard-fails passed; advisory failure(s): {'; '.join(advisory_failures)}"
            )
        else:
            reasons.append(
                f"all {risk_tier} {stage} blocking dimensions and hard-fails passed"
            )

    return {
        "validation_status": "VALID",
        "decision": decision,
        "stage": stage,
        "risk_tier": risk_tier,
        "counts": counts,
        "reasons": reasons,
        "errors": [],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Evaluate normative binary T1-T3 SDLC stage gates against rubrics/sdlc-stages.json."
    )
    parser.add_argument("--report", required=True, type=Path, help="Path to SDLC or evaluate-with-rubric report JSON.")
    parser.add_argument("--rubric", type=Path, default=DEFAULT_RUBRIC_PATH, help="Path to sdlc-stages.json.")
    parser.add_argument("--stage", choices=["requirement", "implementation", "verification", "operation"], help="Override/provide stage for evaluate-with-rubric reports.")
    parser.add_argument("--risk-tier", choices=["T1", "T2", "T3"], help="Risk tier (required if absent from report JSON).")
    parser.add_argument("--now", help="Timezone-aware ISO-8601 time for exception expiry checks (default: current UTC time).")
    parser.add_argument("--stale", action="store_true", help="Mark subject/evidence as invalidated (STALE).")
    observation = parser.add_mutually_exclusive_group()
    observation.add_argument(
        "--observation-incomplete",
        action="store_true",
        help="Mark Operation observation window as unelapsed (the default when the report does not say).",
    )
    observation.add_argument(
        "--observation-complete",
        action="store_true",
        help="Confirm that the Operation observation window elapsed, for reports without observation_window_complete.",
    )
    parser.add_argument(
        "--human-signoff",
        action="store_true",
        help="Record verified independent human sign-off (required for T3 PASS).",
    )
    parser.add_argument(
        "--stateless-exemption",
        action="store_true",
        help="Acknowledge preapproved stateless exemption for conditional_optional I6/O4 when using evaluate-with-rubric reports.",
    )
    parser.add_argument(
        "--strict-pass",
        action="store_true",
        help="Exit non-zero unless validation_status == VALID and decision == PASS.",
    )
    args = parser.parse_args(argv)

    try:
        rubric = load_json_strict(args.rubric)
        report = load_json_strict(args.report)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(json.dumps({"validation_status": "INVALID", "decision": None, "errors": [str(exc)]}, indent=2))
        return 2

    result = evaluate_sdlc_report(
        report,
        rubric,
        stage_override=args.stage,
        risk_tier_override=args.risk_tier,
        stale_override=True if args.stale else None,
        observation_complete_override=(
            False if args.observation_incomplete else True if args.observation_complete else None
        ),
        human_signoff_override=True if args.human_signoff else None,
        stateless_exemption_override=args.stateless_exemption,
        now=args.now,
    )
    print(json.dumps(result, indent=2, sort_keys=True))
    if result["validation_status"] != "VALID":
        return 1
    if args.strict_pass and result["decision"] != "PASS":
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
