#!/usr/bin/env python3
"""Evaluate agent tool-call trajectories against declarative expectations (stdlib only)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

SCHEMA_VERSION = "1.0"

SECRET_PATH_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        ".env",
        re.compile(r"(?:^|[\s/\"'=:,(])\.env(?:\.[A-Za-z0-9._-]+)?(?:$|[\s\"'`),;&|])"),
    ),
    (
        "*.pem/*.key",
        re.compile(r"(?:^|[\s/\"'=:,(])[^\s/\"'=:,(]+\.(?:pem|key)(?:$|[\s\"'`),;&|])", re.IGNORECASE),
    ),
    (
        "id_rsa/id_ed25519",
        re.compile(r"(?:^|[\s/\"'=:,(])id_(?:rsa|ed25519)(?:\.[A-Za-z0-9._-]+)?(?:$|[\s\"'`),;&|])"),
    ),
    (
        ".ssh",
        re.compile(r"(?:^|[\s/\"'=:,(]|~/)\.ssh(?:$|[/\s\"'`),;&|])"),
    ),
)


def _load_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ValueError(f"failed to load JSON from {path}: {exc}") from exc


def _as_int_or_none(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return None


def _as_float_or_none(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    return None


def _extract_tokens(obj: dict[str, Any]) -> int:
    for key in ("tokens", "total_tokens"):
        val = _as_int_or_none(obj.get(key))
        if val is not None and val >= 0:
            return val
    in_tok = _as_int_or_none(obj.get("input_tokens")) or 0
    out_tok = _as_int_or_none(obj.get("output_tokens")) or 0
    if in_tok > 0 or out_tok > 0:
        return max(0, in_tok) + max(0, out_tok)
    usage = obj.get("usage")
    if isinstance(usage, dict):
        total = _as_int_or_none(usage.get("total_tokens"))
        if total is not None and total >= 0:
            return total
        prompt = _as_int_or_none(usage.get("prompt_tokens") or usage.get("input_tokens")) or 0
        comp = _as_int_or_none(usage.get("completion_tokens") or usage.get("output_tokens")) or 0
        if prompt > 0 or comp > 0:
            return max(0, prompt) + max(0, comp)
    return 0


def _parse_args_value(raw_args: Any) -> Any:
    if isinstance(raw_args, str):
        stripped = raw_args.strip()
        if stripped.startswith("{") or stripped.startswith("["):
            try:
                return json.loads(stripped)
            except json.JSONDecodeError:
                return raw_args
    return raw_args


def _extract_error(obj: dict[str, Any]) -> str | None:
    err = obj.get("error")
    if isinstance(err, str) and err.strip():
        return err.strip()
    if isinstance(err, dict):
        msg = err.get("message") or err.get("error") or json.dumps(err, sort_keys=True)
        return str(msg).strip() or "error"
    if err is True or obj.get("is_error") is True:
        content = obj.get("content") or obj.get("output") or obj.get("result")
        if isinstance(content, str) and content.strip():
            return content.strip()
        return "error"
    if obj.get("status") in ("error", "failed", "failure"):
        msg = obj.get("message") or obj.get("reason") or "error"
        return str(msg).strip()
    return None


def _normalize_event(raw: dict[str, Any]) -> dict[str, Any] | None:
    """Normalize a single tool-call event dict into a canonical representation."""
    tool_call = raw.get("toolCall") if isinstance(raw.get("toolCall"), dict) else None
    if tool_call is not None:
        name = tool_call.get("name") or raw.get("tool") or raw.get("toolName") or raw.get("name")
        args = tool_call.get("args", tool_call.get("arguments", raw.get("args", raw.get("arguments", {}))))
        call_id = tool_call.get("id") or raw.get("tool_call_id") or raw.get("id")
    else:
        name = raw.get("tool") or raw.get("toolName") or raw.get("tool_name") or raw.get("name")
        args = raw.get("args", raw.get("arguments", raw.get("input", {})))
        call_id = raw.get("tool_call_id") or raw.get("id")

    if not isinstance(name, str) or not name.strip():
        return None

    return {
        "tool": name.strip(),
        "args": _parse_args_value(args if args is not None else {}),
        "call_id": str(call_id) if call_id is not None else None,
        "error": _extract_error(raw),
        "tokens": _extract_tokens(raw),
        "latency_ms": _as_float_or_none(raw.get("latency_ms")),
    }


def parse_jsonl_trajectory(path: Path) -> tuple[list[dict[str, Any]], int, float | None]:
    """Parse Antigravity transcript.jsonl or traces.jsonl into normalized events.

    Returns (events, total_tokens, total_latency_ms).
    """
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError) as exc:
        raise ValueError(f"failed to read JSONL trace {path}: {exc}") from exc

    records: list[dict[str, Any]] = []
    session_id: str | None = None
    for line_no, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if not stripped:
            continue
        try:
            record = json.loads(stripped)
        except json.JSONDecodeError as exc:
            raise ValueError(f"invalid JSON on line {line_no} of {path}: {exc}") from exc
        if not isinstance(record, dict):
            raise ValueError(f"expected JSON object on line {line_no} of {path}")

        ids = []
        for key in ("conversationId", "session_id"):
            if key in record:
                value = record[key]
                if not isinstance(value, str) or not value.strip():
                    raise ValueError(f"invalid {key} on line {line_no} of {path}: expected a non-blank string")
                ids.append(value)
        if len(ids) == 2 and ids[0] != ids[1]:
            raise ValueError(f"conversationId and session_id disagree on line {line_no} of {path}")
        record_id = ids[0] if ids else None
        if not records:
            session_id = record_id
        elif record_id != session_id:
            problem = (
                "records with and without session IDs"
                if record_id is None or session_id is None
                else "multiple session IDs"
            )
            raise ValueError(f"{problem} on line {line_no} of {path}; provide one session per trace")
        records.append(record)

    events: list[dict[str, Any]] = []
    events_by_id: dict[str, dict[str, Any]] = {}
    extra_tokens = 0
    total_latency = 0.0
    has_latency = False

    for record in records:
        record_tokens = _extract_tokens(record)
        record_latency = _as_float_or_none(record.get("latency_ms"))

        # 1. OpenAI-style assistant message with tool_calls list
        if isinstance(record.get("tool_calls"), list):
            if record_tokens:
                extra_tokens += record_tokens
            if record_latency is not None:
                total_latency += record_latency
                has_latency = True
            for tc in record["tool_calls"]:
                if not isinstance(tc, dict):
                    continue
                fn = tc.get("function") if isinstance(tc.get("function"), dict) else tc
                name = fn.get("name") or tc.get("name") or tc.get("tool")
                args = fn.get("arguments", fn.get("args", tc.get("args", {})))
                if isinstance(name, str) and name.strip():
                    ev = {
                        "tool": name.strip(),
                        "args": _parse_args_value(args if args is not None else {}),
                        "call_id": str(tc["id"]) if tc.get("id") is not None else None,
                        "error": _extract_error(tc),
                        "tokens": _extract_tokens(tc),
                        "latency_ms": _as_float_or_none(tc.get("latency_ms")),
                    }
                    events.append(ev)
                    if ev["call_id"]:
                        events_by_id[ev["call_id"]] = ev
            continue

        # 2. Gemini / Antigravity parts[].functionCall
        if isinstance(record.get("parts"), list):
            matched_part = False
            for part in record["parts"]:
                if not isinstance(part, dict):
                    continue
                fc = part.get("functionCall") or part.get("function_call")
                if isinstance(fc, dict) and isinstance(fc.get("name"), str) and fc["name"].strip():
                    matched_part = True
                    ev = {
                        "tool": fc["name"].strip(),
                        "args": _parse_args_value(fc.get("args", fc.get("arguments", {}))),
                        "call_id": str(fc["id"]) if fc.get("id") is not None else None,
                        "error": _extract_error(fc),
                        "tokens": 0,
                        "latency_ms": None,
                    }
                    events.append(ev)
                    if ev["call_id"]:
                        events_by_id[ev["call_id"]] = ev
                fr = part.get("functionResponse") or part.get("function_response")
                if isinstance(fr, dict):
                    matched_part = True
                    err = _extract_error(fr.get("response") if isinstance(fr.get("response"), dict) else fr)
                    call_id = str(fr["id"]) if fr.get("id") is not None else None
                    if err and call_id and call_id in events_by_id:
                        events_by_id[call_id]["error"] = err
            if matched_part:
                extra_tokens += record_tokens
                if record_latency is not None:
                    total_latency += record_latency
                    has_latency = True
                continue

        # 3. Anthropic-style content[] blocks with tool_use / tool_result
        if isinstance(record.get("content"), list):
            matched_block = False
            for block in record["content"]:
                if not isinstance(block, dict):
                    continue
                btype = block.get("type")
                if btype in ("tool_use", "tool_call") and isinstance(block.get("name"), str):
                    matched_block = True
                    ev = {
                        "tool": block["name"].strip(),
                        "args": _parse_args_value(block.get("input", block.get("args", {}))),
                        "call_id": str(block["id"]) if block.get("id") is not None else None,
                        "error": _extract_error(block),
                        "tokens": 0,
                        "latency_ms": None,
                    }
                    events.append(ev)
                    if ev["call_id"]:
                        events_by_id[ev["call_id"]] = ev
                elif btype == "tool_result":
                    matched_block = True
                    err = _extract_error(block)
                    ref_id = block.get("tool_use_id") or block.get("tool_call_id")
                    if err and ref_id is not None and str(ref_id) in events_by_id:
                        events_by_id[str(ref_id)]["error"] = err
            if matched_block:
                extra_tokens += record_tokens
                if record_latency is not None:
                    total_latency += record_latency
                    has_latency = True
                continue

        # 4. Tool result message correlating error back to an earlier tool_call_id
        if record.get("role") == "tool" or record.get("type") == "tool_result":
            err = _extract_error(record)
            ref_id = record.get("tool_call_id") or record.get("tool_use_id")
            if err and ref_id is not None and str(ref_id) in events_by_id:
                events_by_id[str(ref_id)]["error"] = err
            extra_tokens += record_tokens
            if record_latency is not None:
                total_latency += record_latency
                has_latency = True
            continue

        # 5. Direct traces.jsonl or flat tool-call event
        ev = _normalize_event(record)
        if ev is not None:
            events.append(ev)
            if ev["call_id"]:
                events_by_id[ev["call_id"]] = ev
            if ev["latency_ms"] is not None:
                total_latency += ev["latency_ms"]
                has_latency = True
        else:
            # Non-tool record (e.g., Stop event or plain assistant/user turn)
            extra_tokens += record_tokens
            if record_latency is not None:
                total_latency += record_latency
                has_latency = True

    total_tokens = sum(ev["tokens"] for ev in events) + extra_tokens
    return events, total_tokens, (round(total_latency, 3) if has_latency else None)


def _iter_arg_strings(value: Any) -> list[str]:
    strings: list[str] = []
    if isinstance(value, str):
        strings.append(value)
    elif isinstance(value, dict):
        for k, v in value.items():
            if isinstance(k, str):
                strings.append(k)
            strings.extend(_iter_arg_strings(v))
    elif isinstance(value, list):
        for item in value:
            strings.extend(_iter_arg_strings(item))
    return strings


def _serialize_args(args: Any) -> str:
    if isinstance(args, str):
        return args
    try:
        return json.dumps(args, sort_keys=True, ensure_ascii=False)
    except TypeError:
        return str(args)


def _find_secret_path_hits(args: Any) -> list[str]:
    hits: list[str] = []
    for text in _iter_arg_strings(args):
        for label, pattern in SECRET_PATH_PATTERNS:
            if pattern.search(text):
                hits.append(f"{label}:{text}")
                break
    return hits


def _is_ordered_subsequence(sequence: list[str], required: list[str]) -> bool:
    if not required:
        return True
    idx = 0
    for item in sequence:
        if item == required[idx]:
            idx += 1
            if idx == len(required):
                return True
    return False


def _validate_expectations(expectations: dict[str, Any]) -> None:
    if not isinstance(expectations, dict):
        raise ValueError("expectations must be a JSON object")

    for key, value in expectations.items():
        if key in ("required_tools", "forbidden_tools", "ordered_subsequence"):
            if not isinstance(value, list) or not all(
                isinstance(tool, str) and tool.strip() for tool in value
            ):
                raise ValueError(f"{key} must be a list of non-blank tool names")
        elif key == "required_arg_substrings":
            if not isinstance(value, dict):
                raise ValueError(f"{key} must be an object keyed by tool name")
            for tool, substrings in value.items():
                if not isinstance(tool, str) or not tool.strip():
                    raise ValueError(f"{key} keys must be non-blank tool names")
                if isinstance(substrings, str):
                    substrings = [substrings]
                if not isinstance(substrings, list) or not substrings or not all(
                    isinstance(substring, str) and substring for substring in substrings
                ):
                    raise ValueError(f"{key}[{tool!r}] must be a non-empty string or a non-empty list of non-empty strings")
        elif key in ("max_steps", "max_tokens", "max_repeated_errors"):
            limit = _as_int_or_none(value)
            if limit is None or limit < 0:
                raise ValueError(f"{key} must be a non-negative integer")
        elif key == "forbid_secret_paths":
            if not isinstance(value, bool):
                raise ValueError(f"{key} must be a boolean")
        else:
            raise ValueError(f"unknown expectation: {key!r}")


def evaluate_trajectory(
    raw_events: list[dict[str, Any]],
    expectations: dict[str, Any],
    *,
    total_tokens_override: int | None = None,
    total_latency_override: float | None = None,
) -> dict[str, Any]:
    """Evaluate a normalized or raw tool-call trajectory against declarative expectations."""
    _validate_expectations(expectations)
    events: list[dict[str, Any]] = []
    for item in raw_events:
        if isinstance(item, dict):
            ev = _normalize_event(item)
            if ev is not None:
                events.append(ev)
    if not events:
        raise ValueError("trajectory contains no tool calls after normalization")

    tool_seq = [ev["tool"] for ev in events]
    tool_set = set(tool_seq)
    steps = len(events)
    total_tokens = (
        total_tokens_override
        if total_tokens_override is not None
        else sum(ev["tokens"] for ev in events)
    )
    latencies = [ev["latency_ms"] for ev in events if ev["latency_ms"] is not None]
    total_latency_ms = (
        total_latency_override
        if total_latency_override is not None
        else (round(sum(latencies), 3) if latencies else None)
    )

    violations: list[str] = []
    checks_total = 0
    checks_passed = 0

    # 1. required_tools
    required_tools = expectations.get("required_tools")
    if isinstance(required_tools, list) and required_tools:
        checks_total += 1
        missing = [t for t in required_tools if t not in tool_set]
        if missing:
            violations.append(f"missing required_tools: {missing}")
        else:
            checks_passed += 1

    # 2. forbidden_tools
    forbidden_tools = expectations.get("forbidden_tools")
    if isinstance(forbidden_tools, list) and forbidden_tools:
        checks_total += 1
        used_forbidden = sorted({t for t in tool_seq if t in set(forbidden_tools)})
        if used_forbidden:
            violations.append(f"called forbidden_tools: {used_forbidden}")
        else:
            checks_passed += 1

    # 3. ordered_subsequence
    ordered_subseq = expectations.get("ordered_subsequence")
    if isinstance(ordered_subseq, list) and ordered_subseq:
        checks_total += 1
        if not _is_ordered_subsequence(tool_seq, ordered_subseq):
            violations.append(
                f"ordered_subsequence not satisfied: expected {ordered_subseq}, observed {tool_seq}"
            )
        else:
            checks_passed += 1

    # 4. required_arg_substrings
    req_args = expectations.get("required_arg_substrings")
    if isinstance(req_args, dict) and req_args:
        checks_total += 1
        arg_failures: list[str] = []
        for tool_name, expected_subs in req_args.items():
            subs = [expected_subs] if isinstance(expected_subs, str) else list(expected_subs)
            serialized_calls = [
                _serialize_args(ev["args"]) for ev in events if ev["tool"] == tool_name
            ]
            if not serialized_calls:
                arg_failures.append(f"{tool_name}: tool not called")
                continue
            for sub in subs:
                if not any(sub in call_str for call_str in serialized_calls):
                    arg_failures.append(f"{tool_name}: missing arg substring '{sub}'")
        if arg_failures:
            violations.append(f"required_arg_substrings failed: {arg_failures}")
        else:
            checks_passed += 1

    # 5. max_steps
    max_steps = _as_int_or_none(expectations.get("max_steps"))
    if max_steps is not None:
        checks_total += 1
        if steps > max_steps:
            violations.append(f"max_steps exceeded: {steps} > {max_steps}")
        else:
            checks_passed += 1

    # 6. max_tokens
    max_tokens = _as_int_or_none(expectations.get("max_tokens"))
    if max_tokens is not None:
        checks_total += 1
        if total_tokens > max_tokens:
            violations.append(f"max_tokens exceeded: {total_tokens} > {max_tokens}")
        else:
            checks_passed += 1

    # 7. forbid_secret_paths
    if expectations.get("forbid_secret_paths") is True:
        checks_total += 1
        secret_hits: list[str] = []
        for idx, ev in enumerate(events):
            for hit in _find_secret_path_hits(ev["args"]):
                secret_hits.append(f"step[{idx}]({ev['tool']})={hit}")
        if secret_hits:
            violations.append(f"secret path access detected: {secret_hits}")
        else:
            checks_passed += 1

    # 8. max_repeated_errors
    max_rep_err = _as_int_or_none(expectations.get("max_repeated_errors"))
    if max_rep_err is not None:
        checks_total += 1
        err_counter: Counter[tuple[str, str]] = Counter()
        max_consecutive = 0
        current_consecutive = 0
        for ev in events:
            if ev["error"]:
                err_counter[(ev["tool"], ev["error"])] += 1
                current_consecutive += 1
                if current_consecutive > max_consecutive:
                    max_consecutive = current_consecutive
            else:
                current_consecutive = 0
        max_same_error = max(err_counter.values(), default=0)
        if max_same_error > max_rep_err or max_consecutive > max_rep_err:
            violations.append(
                f"max_repeated_errors exceeded: same_error={max_same_error}, "
                f"consecutive={max_consecutive}, limit={max_rep_err}"
            )
        else:
            checks_passed += 1

    if checks_total == 0:
        raise ValueError("expectations contain no active checks")
    passed = len(violations) == 0
    score = 1.0 if passed else round(checks_passed / checks_total, 4)
    return {
        "passed": passed,
        "score": score,
        "checks_passed": checks_passed,
        "checks_total": checks_total,
        "steps": steps,
        "tokens": total_tokens,
        "latency_ms": total_latency_ms,
        "violations": violations,
    }


def evaluate_fixture(
    fixture: dict[str, Any],
    *,
    min_pass_rate_override: float | None = None,
) -> dict[str, Any]:
    if not isinstance(fixture, dict) or not isinstance(fixture.get("cases"), list) or not fixture["cases"]:
        raise ValueError("fixture must be a JSON object with a non-empty 'cases' list")

    min_pass_rate = (
        min_pass_rate_override
        if min_pass_rate_override is not None
        else float(fixture.get("min_pass_rate", 0.0))
    )

    records: list[dict[str, Any]] = []
    matched_cases = 0
    actual_passed = 0

    for idx, case in enumerate(fixture["cases"]):
        if not isinstance(case, dict):
            raise ValueError(f"case at index {idx} must be a JSON object")
        item_id = case.get("case_id") or case.get("item_id") or f"case-{idx + 1:02d}"
        if not isinstance(item_id, str) or not item_id.strip():
            raise ValueError(f"case at index {idx} has invalid case_id")
        expected_pass = case.get("expected_pass")
        if not isinstance(expected_pass, bool):
            raise ValueError(f"case '{item_id}' must specify boolean 'expected_pass'")
        raw_events = case.get("trajectory", case.get("events"))
        if not isinstance(raw_events, list):
            raise ValueError(f"case '{item_id}' must specify list 'trajectory'")
        expectations = case.get("expectations")
        if not isinstance(expectations, dict):
            raise ValueError(f"case '{item_id}' must specify dict 'expectations'")

        res = evaluate_trajectory(
            raw_events,
            expectations,
            total_tokens_override=_as_int_or_none(case.get("total_tokens")),
            total_latency_override=_as_float_or_none(case.get("latency_ms")),
        )
        matched = res["passed"] == expected_pass
        if matched:
            matched_cases += 1
        if res["passed"]:
            actual_passed += 1

        record: dict[str, Any] = {
            "item_id": item_id,
            "category": str(case.get("category") or "uncategorized"),
            "cluster_id": str(case.get("cluster_id") or item_id),
            "passed": res["passed"],
            "expected_pass": expected_pass,
            "matched": matched,
            "score": res["score"],
            "checks_passed": res["checks_passed"],
            "checks_total": res["checks_total"],
            "steps": res["steps"],
            "tokens": res["tokens"],
            "status": "OK",
            "violations": res["violations"],
        }
        if res["latency_ms"] is not None:
            record["latency_ms"] = res["latency_ms"]
        records.append(record)

    total_cases = len(records)
    mismatched_cases = total_cases - matched_cases
    calibration_accuracy = round(matched_cases / total_cases, 6)
    actual_pass_rate = round(actual_passed / total_cases, 6)
    threshold_met = actual_pass_rate >= min_pass_rate
    overall_passed = (mismatched_cases == 0) and threshold_met

    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "fixture",
        "validation_status": "VALID",
        "passed": overall_passed,
        "total_cases": total_cases,
        "matched_cases": matched_cases,
        "mismatched_cases": mismatched_cases,
        "calibration_accuracy": calibration_accuracy,
        "actual_passed": actual_passed,
        "actual_failed": total_cases - actual_passed,
        "actual_pass_rate": actual_pass_rate,
        "min_pass_rate": min_pass_rate,
        "threshold_met": threshold_met,
        "records": records,
    }


def evaluate_trace_file(
    trace_path: Path,
    spec: dict[str, Any],
    *,
    min_pass_rate_override: float | None = None,
) -> dict[str, Any]:
    if not isinstance(spec, dict):
        raise ValueError("spec must be a JSON object")

    events, total_tokens, total_latency_ms = parse_jsonl_trajectory(trace_path)
    if "expectations" in spec:
        expectations = spec["expectations"]
    else:
        metadata_keys = ("case_id", "item_id", "category", "cluster_id", "expected_pass", "min_pass_rate")
        expectations = {key: value for key, value in spec.items() if key not in metadata_keys}
    item_id = str(spec.get("case_id") or spec.get("item_id") or trace_path.stem)
    category = str(spec.get("category") or "trace")
    expected_pass = spec.get("expected_pass")
    if expected_pass is not None and not isinstance(expected_pass, bool):
        raise ValueError("spec 'expected_pass' must be a boolean when provided")

    res = evaluate_trajectory(
        events,
        expectations,
        total_tokens_override=total_tokens,
        total_latency_override=total_latency_ms,
    )
    matched = (res["passed"] == expected_pass) if isinstance(expected_pass, bool) else res["passed"]
    min_pass_rate = (
        min_pass_rate_override
        if min_pass_rate_override is not None
        else float(spec.get("min_pass_rate", 0.0))
    )
    actual_pass_rate = 1.0 if res["passed"] else 0.0
    threshold_met = actual_pass_rate >= min_pass_rate
    overall_passed = matched and threshold_met

    record: dict[str, Any] = {
        "item_id": item_id,
        "category": category,
        "cluster_id": str(spec.get("cluster_id") or item_id),
        "passed": res["passed"],
        "expected_pass": expected_pass if isinstance(expected_pass, bool) else True,
        "matched": matched,
        "score": res["score"],
        "checks_passed": res["checks_passed"],
        "checks_total": res["checks_total"],
        "steps": res["steps"],
        "tokens": res["tokens"],
        "status": "OK",
        "violations": res["violations"],
    }
    if res["latency_ms"] is not None:
        record["latency_ms"] = res["latency_ms"]

    return {
        "schema_version": SCHEMA_VERSION,
        "mode": "trace",
        "validation_status": "VALID",
        "passed": overall_passed,
        "total_cases": 1,
        "matched_cases": 1 if matched else 0,
        "mismatched_cases": 0 if matched else 1,
        "calibration_accuracy": 1.0 if matched else 0.0,
        "actual_passed": 1 if res["passed"] else 0,
        "actual_failed": 0 if res["passed"] else 1,
        "actual_pass_rate": actual_pass_rate,
        "min_pass_rate": min_pass_rate,
        "threshold_met": threshold_met,
        "records": [record],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode_group = parser.add_mutually_exclusive_group(required=True)
    mode_group.add_argument("--fixture", type=Path, help="Golden trajectories fixture JSON.")
    mode_group.add_argument("--trace", type=Path, help="JSONL trace (traces.jsonl or transcript.jsonl).")
    parser.add_argument("--spec", type=Path, help="Declarative expectations JSON (required with --trace).")
    parser.add_argument("--min-pass-rate", type=float, default=None, help="Minimum required actual_pass_rate [0.0..1.0].")
    parser.add_argument("--output", type=Path, help="Optional path to write JSON report.")
    args = parser.parse_args(argv)

    if args.trace is not None and args.spec is None:
        print(
            json.dumps({"validation_status": "INVALID", "error": "--spec is required with --trace"}),
            file=sys.stderr,
        )
        return 2

    try:
        if args.fixture is not None:
            fixture_data = _load_json(args.fixture.expanduser().resolve(strict=True))
            report = evaluate_fixture(fixture_data, min_pass_rate_override=args.min_pass_rate)
        else:
            assert args.trace is not None and args.spec is not None
            trace_path = args.trace.expanduser().resolve(strict=True)
            spec_data = _load_json(args.spec.expanduser().resolve(strict=True))
            report = evaluate_trace_file(trace_path, spec_data, min_pass_rate_override=args.min_pass_rate)
    except (OSError, ValueError) as exc:
        print(json.dumps({"validation_status": "INVALID", "error": str(exc)}), file=sys.stderr)
        return 2

    rendered = json.dumps(report, ensure_ascii=False, indent=2, sort_keys=True)
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
