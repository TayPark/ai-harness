"""Shared packet and report checks for evaluate-with-rubric."""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import stat
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PACKET_VERSION = "1.0"
MAX_TEXT_BYTES = 1_000_000
EXCLUDED_DIRS = {
    ".git", ".mypy_cache", ".pytest_cache", ".ruff_cache", ".venv",
    "__pycache__", "build", "dist", "node_modules", ".work",
}
SECRET_FILENAME = re.compile(
    r"^(?:\.env(?:\..*)?|id_(?:rsa|dsa|ecdsa|ed25519)(?:\..*)?|"
    r".*\.(?:pem|p12|pfx|key)|.*(?:credentials?|secrets?)(?:\.[^.]+)?)$",
    re.IGNORECASE,
)
SECRET_TEXT_PATTERNS = (
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("bearer_token", re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+")),
    ("credential_assignment", re.compile(
        r"(?i)\b(api[_-]?key|access[_-]?key|client[_-]?secret|secret|password|passwd|token|authorization)"
        r"(\s*[:=]\s*)(?:\"[^\"\r\n]*\"|'[^'\r\n]*'|[^\s,;]+)"
    )),
    ("aws_access_key", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9_]{20,}\b")),
    ("email", re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.IGNORECASE)),
    ("national_id", re.compile(r"\b\d{6}-?[1-8]\d{6}\b")),
)


def canonical_json(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def _reject_constant(value: str) -> None:
    raise ValueError(f"invalid JSON constant: {value}")


def _finite_float(raw: str) -> float:
    parsed = float(raw)
    if not math.isfinite(parsed):
        raise ValueError(f"non-finite JSON float: {raw}")
    return parsed


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def load_json(path: Path) -> Any:
    return json.loads(
        path.read_text(encoding="utf-8"),
        object_pairs_hook=_unique_object,
        parse_constant=_reject_constant,
        parse_float=_finite_float,
    )


def normalize_timestamp(value: str | None) -> str:
    if value is None:
        return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError("collected-at must be an ISO 8601 timestamp with a timezone") from exc
    if parsed.tzinfo is None:
        raise ValueError("collected-at must include a timezone")
    return parsed.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def validate_rubric(rubric: Any) -> list[str]:
    errors: list[str] = []
    if not isinstance(rubric, dict):
        return ["rubric must be a JSON object"]
    if set(rubric) != {"rubric_id", "version", "evaluation_mode", "verdict_guide", "target_types"}:
        errors.append("rubric must contain only rubric_id, version, evaluation_mode, verdict_guide, target_types")
    for key in ("rubric_id", "version"):
        if not isinstance(rubric.get(key), str) or not rubric[key].strip():
            errors.append(f"rubric.{key} must be a non-empty string")
    if rubric.get("evaluation_mode") != "binary":
        errors.append("rubric.evaluation_mode must be 'binary'")
    guide = rubric.get("verdict_guide")
    expected_guide = {"PASS", "FAIL", "INSUFFICIENT_EVIDENCE", "NOT_APPLICABLE"}
    if not isinstance(guide, dict) or set(guide) != expected_guide or not all(
        isinstance(value, str) and value.strip() for value in guide.values()
    ):
        errors.append("rubric.verdict_guide must define non-empty guidance for PASS, FAIL, INSUFFICIENT_EVIDENCE, NOT_APPLICABLE")
    target_types = rubric.get("target_types")
    if not isinstance(target_types, dict) or not target_types:
        errors.append("rubric.target_types must be a non-empty object")
        return errors
    for type_id, spec in target_types.items():
        if not isinstance(type_id, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", type_id):
            errors.append(f"invalid target type id: {type_id}")
        if not isinstance(spec, dict) or set(spec) != {"dimensions", "critical_conditions"}:
            errors.append(f"target type {type_id} must contain only dimensions and critical_conditions")
            continue
        dimensions = spec.get("dimensions")
        conditions = spec.get("critical_conditions")
        if not isinstance(dimensions, list) or not dimensions:
            errors.append(f"target type {type_id} needs at least one dimension")
            dimensions = []
        if not isinstance(conditions, list) or not conditions:
            errors.append(f"target type {type_id} needs at least one critical condition")
            conditions = []
        ids: set[str] = set()
        expected_dim_keys = {
            "id", "name", "severity", "applicability", "criterion",
            "pass_boundary", "fail_boundary", "edge_cases", "required_evidence",
        }
        for item in dimensions:
            if not isinstance(item, dict) or set(item) != expected_dim_keys:
                errors.append(f"target type {type_id} has an invalid dimension")
                continue
            ident = item.get("id")
            if not isinstance(ident, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", ident) or ident in ids:
                errors.append(f"target type {type_id} has an invalid or duplicate dimension id: {ident}")
            else:
                ids.add(ident)
            for field in ("name", "criterion", "pass_boundary", "fail_boundary", "required_evidence"):
                if not isinstance(item.get(field), str) or not item[field].strip():
                    errors.append(f"dimension {ident} requires non-empty {field}")
            edge_cases = item.get("edge_cases")
            if not isinstance(edge_cases, list) or not edge_cases or not all(
                isinstance(ec, str) and ec.strip() for ec in edge_cases
            ):
                errors.append(f"dimension {ident} requires non-empty edge_cases string array")
            if item.get("severity") not in ("BLOCKING", "ADVISORY"):
                errors.append(f"dimension {ident} severity must be BLOCKING or ADVISORY")
            if item.get("applicability") not in ("required", "optional"):
                errors.append(f"dimension {ident} applicability must be required or optional")
        condition_ids: set[str] = set()
        expected_cond_keys = {"id", "description", "trigger_boundary", "clear_boundary", "applicability"}
        for item in conditions:
            if not isinstance(item, dict) or set(item) != expected_cond_keys:
                errors.append(f"target type {type_id} has an invalid critical condition")
                continue
            ident = item.get("id")
            if not isinstance(ident, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,47}", ident) or ident in condition_ids:
                errors.append(f"target type {type_id} has an invalid or duplicate critical condition id: {ident}")
            else:
                condition_ids.add(ident)
            for field in ("description", "trigger_boundary", "clear_boundary"):
                if not isinstance(item.get(field), str) or not item[field].strip():
                    errors.append(f"critical condition {ident} requires non-empty {field}")
            if item.get("applicability") not in ("required", "optional"):
                errors.append(f"critical condition {ident} applicability must be required or optional")
    return errors


def _redact(text: str) -> tuple[str, list[dict[str, Any]]]:
    results: list[dict[str, Any]] = []
    for label, pattern in SECRET_TEXT_PATTERNS:
        text, count = pattern.subn(
            lambda match: (match.group(1) + match.group(2) + '"[REDACTED_SECRET]"')
            if label == "credential_assignment" else f"[REDACTED_{label.upper()}]",
            text,
        )
        if count:
            results.append({"type": label, "count": count})
    return text, results


def _is_secret_filename(relative_path: str) -> bool:
    return any(SECRET_FILENAME.fullmatch(part) for part in Path(relative_path).parts)


def _read_and_hash(path: Path, *, capture_bytes: bool = True) -> tuple[str, int, bytes | None]:
    before = path.stat()
    hasher = hashlib.sha256()
    chunks: list[bytes] | None = [] if capture_bytes and before.st_size <= MAX_TEXT_BYTES else None
    size = 0
    with path.open("rb") as source:
        while chunk := source.read(65536):
            hasher.update(chunk)
            size += len(chunk)
            if chunks is not None:
                if size <= MAX_TEXT_BYTES:
                    chunks.append(chunk)
                else:
                    chunks = None
    after = path.stat()
    if (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns) != (
        after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns
    ):
        raise RuntimeError(f"target changed while packet was being created: {path.name}")
    data = b"".join(chunks) if chunks is not None else None
    return hasher.hexdigest(), size, data


def _collect_paths(root: Path, scope_kind: str) -> tuple[list[tuple[str, Path | None, str | None]], list[dict[str, str]]]:
    entries: list[tuple[str, Path | None, str | None]] = []
    exclusions: list[dict[str, str]] = []
    if scope_kind == "file":
        entries.append((root.name, root, None))
        return entries, exclusions
    for current, dirnames, filenames in os.walk(root, topdown=True, followlinks=False):
        current_path = Path(current)
        kept_dirs: list[str] = []
        for name in sorted(dirnames):
            path = current_path / name
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                exclusions.append({
                    "path": relative, "reason": "symbolic_link_directory",
                    "sha256": digest(os.fsencode(os.readlink(path))),
                })
            elif name in EXCLUDED_DIRS:
                exclusions.append({"path": relative, "reason": "generated_or_dependency_directory", "sha256": None})
            else:
                kept_dirs.append(name)
        dirnames[:] = kept_dirs
        for name in sorted(filenames):
            path = current_path / name
            relative = path.relative_to(root).as_posix()
            if path.is_symlink():
                entries.append((relative, path, "symbolic_link"))
            elif not stat.S_ISREG(path.lstat().st_mode):
                entries.append((relative, None, "special_file"))
            else:
                entries.append((relative, path, None))
    entries.sort(key=lambda item: item[0])
    exclusions.sort(key=lambda item: item["path"])
    return entries, exclusions


def make_evidence(root: Path, scope_kind: str, collected_at: str) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    paths, exclusions = _collect_paths(root, scope_kind)
    evidence: list[dict[str, Any]] = []
    for index, (relative, path, omission) in enumerate(paths, start=1):
        record: dict[str, Any] = {
            "id": f"E{index:04d}", "path": relative, "location": relative,
            "sha256": None, "size_bytes": None, "collected_at": collected_at,
            "content_status": "OMITTED", "omission_reason": None,
            "inspection": {"content_type": None, "redactions": []}, "content": None,
        }
        if omission:
            record["omission_reason"] = omission
            if omission == "symbolic_link":
                link_data = os.fsencode(os.readlink(path)) if path is not None else b""
                record["sha256"], record["size_bytes"] = digest(link_data), len(link_data)
                record["inspection"]["content_type"] = "SYMLINK"
            else:
                record["inspection"]["content_type"] = "SPECIAL_FILE"
        else:
            assert path is not None
            is_secret = _is_secret_filename(relative)
            file_hash, size, raw_bytes = _read_and_hash(path, capture_bytes=not is_secret)
            record["sha256"], record["size_bytes"] = file_hash, size
            if is_secret:
                record["omission_reason"] = "sensitive_filename"
                record["inspection"]["content_type"] = "OMITTED_BY_FILENAME_POLICY"
            elif raw_bytes is None:
                record["omission_reason"] = "file_over_1000000_bytes"
                record["inspection"]["content_type"] = "SIZE_LIMIT"
            else:
                try:
                    decoded = raw_bytes.decode("utf-8", errors="strict")
                except UnicodeDecodeError:
                    record["omission_reason"] = "not_utf8_text"
                    record["inspection"]["content_type"] = "NON_UTF8"
                else:
                    sanitized, redactions = _redact(decoded)
                    record["content_status"] = "INCLUDED"
                    record["inspection"] = {"content_type": "UTF8_TEXT", "redactions": redactions}
                    record["content"] = sanitized
        evidence.append(record)
    scope = {
        "kind": scope_kind,
        "root_label": root.name,
        "files_discovered": len(evidence),
        "files_included": sum(item["content_status"] == "INCLUDED" for item in evidence),
        "files_omitted": sum(item["content_status"] == "OMITTED" for item in evidence),
        "excluded_directories": exclusions,
    }
    return evidence, scope


def make_packet(target: Path, target_type: str, task: str, rubric: dict[str, Any], collected_at: str | None = None) -> dict[str, Any]:
    rubric_errors = validate_rubric(rubric)
    if rubric_errors:
        raise ValueError("invalid rubric: " + "; ".join(rubric_errors))
    if not isinstance(target_type, str) or target_type not in rubric["target_types"]:
        raise ValueError(f"target type is not defined by rubric: {target_type}")
    if not isinstance(task, str) or not task.strip():
        raise ValueError("task must be a non-empty string")
    root = target.expanduser().resolve(strict=True)
    if not root.is_file() and not root.is_dir():
        raise ValueError("target must be a regular file or directory")
    scope_kind = "file" if root.is_file() else "directory"
    timestamp = normalize_timestamp(collected_at)
    evidence, scope = make_evidence(root, scope_kind, timestamp)
    packet: dict[str, Any] = {
        "packet_schema_version": PACKET_VERSION,
        "packet_id": "",
        "created_at": timestamp,
        "task": task.strip(),
        "target_type": target_type,
        "rubric": rubric,
        "rubric_sha256": digest(canonical_json(rubric)),
        "target": scope,
        "evidence": evidence,
    }
    unsigned = dict(packet)
    unsigned.pop("packet_id")
    packet["packet_id"] = "pkt_" + digest(canonical_json(unsigned))
    return packet


def packet_errors(packet: Any) -> list[str]:
    if not isinstance(packet, dict):
        return ["packet must be a JSON object"]
    required = {"packet_schema_version", "packet_id", "created_at", "task", "target_type", "rubric", "rubric_sha256", "target", "evidence"}
    errors = ["packet has missing or unknown fields"] if set(packet) != required else []
    if packet.get("packet_schema_version") != PACKET_VERSION:
        errors.append("unsupported packet schema version")
    if not isinstance(packet.get("packet_id"), str) or not packet["packet_id"].startswith("pkt_"):
        errors.append("invalid packet_id")
    if not isinstance(packet.get("created_at"), str):
        errors.append("invalid packet created_at")
    else:
        try:
            normalize_timestamp(packet["created_at"])
        except ValueError:
            errors.append("invalid packet created_at")
    if not isinstance(packet.get("task"), str) or not packet["task"].strip():
        errors.append("invalid packet task")
    errors.extend(validate_rubric(packet.get("rubric")))
    rubric = packet.get("rubric")
    if isinstance(rubric, dict):
        target_type = packet.get("target_type")
        if not isinstance(target_type, str) or target_type not in rubric.get("target_types", {}):
            errors.append("packet target_type is not defined in its rubric")
        if packet.get("rubric_sha256") != digest(canonical_json(rubric)):
            errors.append("packet rubric hash mismatch")
    target = packet.get("target")
    if not isinstance(target, dict) or set(target) != {"kind", "root_label", "files_discovered", "files_included", "files_omitted", "excluded_directories"}:
        errors.append("invalid packet target scope")
    elif target.get("kind") not in ("file", "directory") or not isinstance(target.get("root_label"), str):
        errors.append("invalid packet target scope")
    evidence = packet.get("evidence")
    if not isinstance(evidence, list):
        errors.append("packet evidence must be an array")
    else:
        ids: set[str] = set()
        for item in evidence:
            if not isinstance(item, dict) or set(item) != {
                "id", "path", "location", "sha256", "size_bytes", "collected_at", "content_status",
                "omission_reason", "inspection", "content",
            }:
                errors.append("invalid packet evidence entry")
                continue
            ident = item.get("id")
            path = item.get("path")
            if not isinstance(ident, str) or not re.fullmatch(r"E\d{4,}", ident) or ident in ids:
                errors.append(f"invalid or duplicate evidence id: {ident}")
            else:
                ids.add(ident)
            if not isinstance(path, str) or "\\" in path or Path(path).is_absolute() or ".." in Path(path).parts or item.get("location") != path:
                errors.append(f"invalid evidence location: {path}")
            if item.get("content_status") not in ("INCLUDED", "OMITTED"):
                errors.append(f"invalid content status for {ident}")
            if item.get("content_status") == "INCLUDED" and not isinstance(item.get("content"), str):
                errors.append(f"included evidence has no text: {ident}")
            if item.get("content_status") == "OMITTED" and item.get("content") is not None:
                errors.append(f"omitted evidence must not contain text: {ident}")
            if item.get("sha256") is not None and not re.fullmatch(r"[0-9a-f]{64}", str(item["sha256"])):
                errors.append(f"invalid evidence hash: {ident}")
    if not errors:
        unsigned = dict(packet)
        stored_id = unsigned.pop("packet_id")
        if stored_id != "pkt_" + digest(canonical_json(unsigned)):
            errors.append("packet id does not match packet contents")
    return errors


def packet_snapshot_matches(packet: dict[str, Any], target: Path) -> bool:
    root = target.expanduser().resolve(strict=True)
    kind = "file" if root.is_file() else "directory" if root.is_dir() else ""
    if not kind or kind != packet["target"]["kind"]:
        return False
    evidence, scope = make_evidence(root, kind, packet["created_at"])
    return scope == packet["target"] and evidence == packet["evidence"]


def _valid_refs(refs: Any, evidence_by_id: dict[str, dict[str, Any]], require_one: bool, label: str, errors: list[str]) -> None:
    if not isinstance(refs, list) or any(not isinstance(ref, str) for ref in refs) or len(refs) != len(set(refs)):
        errors.append(f"{label} evidence_refs must be a unique string array")
        return
    if require_one and not refs:
        errors.append(f"{label} must cite at least one evidence item")
    for ref in refs:
        item = evidence_by_id.get(ref)
        if item is None:
            errors.append(f"{label} cites unknown evidence: {ref}")
        elif item["content_status"] != "INCLUDED":
            errors.append(f"{label} cites evidence without included content: {ref}")


_SLICE_ID_RE = re.compile(r"^(?:(?:REQ|PLAN|IMPL|VER|OP|SEC)-)?[0-9]{2,}$")
_STAGE_REF_RE = re.compile(r"^(REQ|PLAN|IMPL|VER|OP|SEC)-([0-9]{2,})$")


def _evaluate_alignment_slices(
    slices: Any,
    evidence_by_id: dict[str, dict[str, Any]],
    errors: list[str],
) -> tuple[bool, bool]:
    if not isinstance(slices, list):
        errors.append("report alignment_slices must be an array")
        return False, False
    seen_slices: set[str] = set()
    slice_failed = False
    slice_inconclusive = False
    for item in slices:
        if not isinstance(item, dict) or set(item) != {"slice_id", "stage_refs", "status", "evidence_refs", "rationale"}:
            errors.append("invalid alignment_slices entry")
            continue
        slice_id = item.get("slice_id")
        if not isinstance(slice_id, str) or not re.fullmatch(r"[0-9]{2,}", slice_id) or slice_id in seen_slices:
            errors.append(f"invalid or duplicate alignment slice_id: {slice_id}")
            continue
        seen_slices.add(slice_id)
        stage_refs = item.get("stage_refs")
        if not isinstance(stage_refs, list) or len(stage_refs) < 2 or len(stage_refs) != len(set(stage_refs)):
            errors.append(f"alignment slice {slice_id} stage_refs must contain at least 2 unique stage references")
        else:
            for ref in stage_refs:
                match = _STAGE_REF_RE.fullmatch(ref) if isinstance(ref, str) else None
                if not match:
                    errors.append(f"alignment slice {slice_id} has invalid stage_ref: {ref}")
                elif match.group(2) != slice_id:
                    errors.append(f"alignment slice {slice_id} stage_ref {ref} does not match slice number {slice_id}")
        rationale = item.get("rationale")
        if not isinstance(rationale, str) or not rationale.strip():
            errors.append(f"alignment slice {slice_id} needs a rationale")
        status = item.get("status")
        if status in ("PASS", "FAIL"):
            _valid_refs(item.get("evidence_refs"), evidence_by_id, True, f"alignment slice {slice_id}", errors)
            slice_failed |= status == "FAIL"
        elif status == "INSUFFICIENT_EVIDENCE":
            _valid_refs(item.get("evidence_refs"), evidence_by_id, False, f"alignment slice {slice_id}", errors)
            slice_inconclusive = True
        else:
            errors.append(f"alignment slice {slice_id} has invalid status")
    return slice_failed, slice_inconclusive


def _evaluate_report_body(
    packet: dict[str, Any],
    report: dict[str, Any],
    errors: list[str],
    *,
    blocking_checks_failed: bool = False,
) -> tuple[dict[str, int], str]:
    rubric = packet["rubric"]
    if report.get("packet_id") != packet["packet_id"]:
        errors.append("report packet_id does not match packet")
    if report.get("rubric_version") != rubric["version"]:
        errors.append("report rubric_version does not match packet rubric")
    if report.get("target_type") != packet["target_type"]:
        errors.append("report target_type does not match packet")
    spec = rubric["target_types"][packet["target_type"]]
    evidence_by_id = {item["id"]: item for item in packet["evidence"]}
    dimensions = report.get("dimensions")
    expected_dims = {item["id"]: item for item in spec["dimensions"]}
    seen_dims: set[str] = set()
    passed_count = 0
    failed_blocking_count = 0
    failed_advisory_count = 0
    required_insufficient = False
    if not isinstance(dimensions, list):
        errors.append("report dimensions must be an array")
        dimensions = []
    for item in dimensions:
        if not isinstance(item, dict) or not (
            {"id", "status", "evidence_refs", "rationale"} <= set(item) <= {"id", "status", "evidence_refs", "rationale", "slice_id"}
        ):
            errors.append("invalid report dimension entry")
            continue
        ident = item.get("id")
        if not isinstance(ident, str):
            errors.append(f"invalid report dimension id: {ident}")
            continue
        rule = expected_dims.get(ident)
        if rule is None or ident in seen_dims:
            errors.append(f"unknown or duplicate report dimension: {ident}")
            continue
        seen_dims.add(ident)
        if "slice_id" in item:
            sid = item["slice_id"]
            if not isinstance(sid, str) or not _SLICE_ID_RE.fullmatch(sid):
                errors.append(f"dimension {ident} has invalid slice_id: {sid}")
        status = item.get("status")
        rationale = item.get("rationale")
        if not isinstance(rationale, str) or not rationale.strip():
            errors.append(f"dimension {ident} needs a rationale")
        if status == "PASS":
            passed_count += 1
            _valid_refs(item.get("evidence_refs"), evidence_by_id, True, f"dimension {ident}", errors)
        elif status == "FAIL":
            if rule["severity"] == "BLOCKING":
                failed_blocking_count += 1
            else:
                failed_advisory_count += 1
            _valid_refs(item.get("evidence_refs"), evidence_by_id, True, f"dimension {ident}", errors)
        elif status == "INSUFFICIENT_EVIDENCE":
            _valid_refs(item.get("evidence_refs"), evidence_by_id, False, f"dimension {ident}", errors)
            required_insufficient |= rule["applicability"] == "required"
        elif status == "NOT_APPLICABLE":
            if rule["applicability"] != "optional":
                errors.append(f"required dimension {ident} cannot be NOT_APPLICABLE")
            if item.get("evidence_refs") != []:
                errors.append(f"dimension {ident} marked NOT_APPLICABLE must have no evidence refs")
        else:
            errors.append(f"dimension {ident} has invalid status")
    missing_dims = set(expected_dims) - seen_dims
    if missing_dims:
        errors.append(f"report is missing dimensions: {sorted(missing_dims)}")

    conditions = report.get("critical_conditions")
    expected_conditions = {item["id"]: item for item in spec["critical_conditions"]}
    seen_conditions: set[str] = set()
    triggered = False
    critical_insufficient = False
    if not isinstance(conditions, list):
        errors.append("report critical_conditions must be an array")
        conditions = []
    for item in conditions:
        if not isinstance(item, dict) or set(item) != {"id", "status", "evidence_refs", "rationale"}:
            errors.append("invalid critical condition entry")
            continue
        ident = item.get("id")
        if not isinstance(ident, str):
            errors.append(f"invalid critical condition id: {ident}")
            continue
        rule = expected_conditions.get(ident)
        if rule is None or ident in seen_conditions:
            errors.append(f"unknown or duplicate critical condition: {ident}")
            continue
        seen_conditions.add(ident)
        if not isinstance(item.get("rationale"), str) or not item["rationale"].strip():
            errors.append(f"critical condition {ident} needs a rationale")
        status = item.get("status")
        if status == "CLEAR" or status == "TRIGGERED":
            _valid_refs(item.get("evidence_refs"), evidence_by_id, True, f"critical condition {ident}", errors)
            triggered |= status == "TRIGGERED"
        elif status == "INSUFFICIENT_EVIDENCE":
            _valid_refs(item.get("evidence_refs"), evidence_by_id, False, f"critical condition {ident}", errors)
            critical_insufficient = True
        elif status == "NOT_APPLICABLE":
            if rule["applicability"] != "optional":
                errors.append(f"required critical condition {ident} cannot be NOT_APPLICABLE")
            if item.get("evidence_refs") != []:
                errors.append(f"critical condition {ident} marked NOT_APPLICABLE must have no evidence refs")
        else:
            errors.append(f"critical condition {ident} has invalid status")
    missing_conditions = set(expected_conditions) - seen_conditions
    if missing_conditions:
        errors.append(f"report is missing critical conditions: {sorted(missing_conditions)}")

    slice_failed = False
    slice_inconclusive = False
    if "alignment_slices" in report:
        slice_failed, slice_inconclusive = _evaluate_alignment_slices(
            report.get("alignment_slices"), evidence_by_id, errors
        )

    evaluated_count = passed_count + failed_blocking_count + failed_advisory_count
    if triggered or blocking_checks_failed or failed_blocking_count > 0 or slice_failed:
        decision = "FAIL"
    elif critical_insufficient or required_insufficient or slice_inconclusive or evaluated_count == 0:
        decision = "INCONCLUSIVE"
    else:
        decision = "PASS"

    counts = {
        "passed_count": passed_count,
        "failed_blocking_count": failed_blocking_count,
        "failed_advisory_count": failed_advisory_count,
    }
    summary = report.get("summary")
    expected_summary_keys = {"passed_count", "failed_blocking_count", "failed_advisory_count", "decision"}
    if not isinstance(summary, dict) or set(summary) != expected_summary_keys:
        errors.append("report summary must contain passed_count, failed_blocking_count, failed_advisory_count, and decision only")
    else:
        for key, expected_val in counts.items():
            claimed = summary.get(key)
            if isinstance(claimed, bool) or not isinstance(claimed, int) or claimed != expected_val:
                errors.append(f"summary {key} must equal locally calculated {expected_val}")
        if summary.get("decision") != decision:
            errors.append(f"summary decision must equal locally calculated {decision}")
    return counts, decision


def evaluate_report(packet: dict[str, Any], report: Any) -> tuple[list[str], dict[str, int] | None, str | None]:
    errors: list[str] = []
    required = {"packet_id", "rubric_version", "target_type", "dimensions", "critical_conditions", "summary"}
    optional = {"alignment_slices"}
    if not isinstance(report, dict) or not (required <= set(report) <= (required | optional)):
        return ["report must contain only the required report fields"], None, None
    counts, decision = _evaluate_report_body(packet, report, errors)
    return errors, counts, decision


_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_V2_REQUIRED_KEYS = {
    "report_schema_version", "packet_id", "rubric_version", "target_type",
    "judge_metadata", "dimensions", "critical_conditions", "summary",
}
_V2_OPTIONAL_KEYS = {"run_telemetry", "alignment_slices"}
_JUDGE_META_REQUIRED = {"model_id", "model_version", "prompt_sha256", "rubric_sha256"}
_JUDGE_META_OPTIONAL = {"provider", "reasoning_effort", "run_index", "temperature"}
_TELEMETRY_KEYS = {
    "blocking_deterministic_checks_passed", "non_blocking_warnings",
    "input_tokens", "output_tokens", "latency_ms", "cost_usd",
}


def _validate_judge_metadata(meta: Any, packet_rubric_sha: str, errors: list[str]) -> None:
    if not isinstance(meta, dict):
        errors.append("judge_metadata must be a JSON object")
        return
    keys = set(meta)
    missing = _JUDGE_META_REQUIRED - keys
    extra = keys - (_JUDGE_META_REQUIRED | _JUDGE_META_OPTIONAL)
    if missing:
        errors.append(f"judge_metadata missing required fields: {sorted(missing)}")
    if extra:
        errors.append(f"judge_metadata has unknown fields: {sorted(extra)}")
    for field in ("model_id", "model_version"):
        val = meta.get(field)
        if not isinstance(val, str) or not val.strip():
            errors.append(f"judge_metadata.{field} must be a non-empty string")
    for field in ("provider", "reasoning_effort"):
        if field in meta and (not isinstance(meta[field], str) or not meta[field].strip()):
            errors.append(f"judge_metadata.{field} must be a non-empty string")
    for field in ("prompt_sha256", "rubric_sha256"):
        val = meta.get(field)
        if not isinstance(val, str) or not _SHA256_RE.fullmatch(val):
            errors.append(f"judge_metadata.{field} must be a 64-character lowercase hex sha256")
    if isinstance(meta.get("rubric_sha256"), str) and meta["rubric_sha256"] != packet_rubric_sha:
        errors.append("judge_metadata.rubric_sha256 does not match packet rubric_sha256")
    if "temperature" not in meta and "reasoning_effort" not in meta:
        errors.append("judge_metadata must record reasoning_effort or temperature")
    if "temperature" in meta:
        temp = meta["temperature"]
        if isinstance(temp, bool) or not isinstance(temp, (int, float)) or not math.isfinite(temp) or not 0 <= temp <= 2:
            errors.append("judge_metadata.temperature must be a finite number from 0 through 2")
    if "run_index" in meta:
        idx = meta["run_index"]
        if isinstance(idx, bool) or not isinstance(idx, int) or idx < 1:
            errors.append("judge_metadata.run_index must be an integer >= 1")


def _validate_run_telemetry(telemetry: Any, errors: list[str]) -> bool | None:
    if not isinstance(telemetry, dict):
        errors.append("run_telemetry must be a JSON object")
        return None
    extra = set(telemetry) - _TELEMETRY_KEYS
    if extra:
        errors.append(f"run_telemetry has unknown fields: {sorted(extra)}")
    blocking_ok: bool | None = None
    if "blocking_deterministic_checks_passed" in telemetry:
        val = telemetry["blocking_deterministic_checks_passed"]
        if not isinstance(val, bool):
            errors.append("run_telemetry.blocking_deterministic_checks_passed must be a boolean")
        else:
            blocking_ok = val
    if "non_blocking_warnings" in telemetry:
        warnings = telemetry["non_blocking_warnings"]
        if not isinstance(warnings, list) or not all(isinstance(w, str) and w.strip() for w in warnings):
            errors.append("run_telemetry.non_blocking_warnings must be a list of non-empty strings")
    for int_field in ("input_tokens", "output_tokens"):
        if int_field in telemetry:
            val = telemetry[int_field]
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                errors.append(f"run_telemetry.{int_field} must be an integer >= 0")
    for num_field in ("latency_ms", "cost_usd"):
        if num_field in telemetry:
            val = telemetry[num_field]
            if isinstance(val, bool) or not isinstance(val, (int, float)) or not math.isfinite(val) or val < 0:
                errors.append(f"run_telemetry.{num_field} must be a finite number >= 0")
    return blocking_ok


def evaluate_report_v2(packet: dict[str, Any], report: Any) -> tuple[list[str], dict[str, int] | None, str | None]:
    errors: list[str] = []
    if not isinstance(report, dict):
        return ["report must be a JSON object"], None, None
    keys = set(report)
    if not (_V2_REQUIRED_KEYS <= keys <= (_V2_REQUIRED_KEYS | _V2_OPTIONAL_KEYS)):
        return ["v2 report has missing or unknown fields"], None, None
    if report.get("report_schema_version") != "2.0":
        return [f"unsupported report_schema_version: {report.get('report_schema_version')!r}"], None, None
    _validate_judge_metadata(report.get("judge_metadata"), packet["rubric_sha256"], errors)
    blocking_ok: bool | None = None
    if "run_telemetry" in report:
        blocking_ok = _validate_run_telemetry(report.get("run_telemetry"), errors)
    counts, decision = _evaluate_report_body(
        packet, report, errors, blocking_checks_failed=(blocking_ok is False)
    )
    summary = report.get("summary")
    if blocking_ok is False and isinstance(summary, dict) and summary.get("decision") == "PASS":
        errors.append("blocking_deterministic_checks_passed=false cannot certify PASS")
    return errors, counts, decision
