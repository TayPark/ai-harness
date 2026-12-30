#!/usr/bin/env python3
"""Multi-model SSOT agent harness CLI (Python 3 standard library only)."""

from __future__ import annotations

import argparse
import datetime
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any
from xml.sax.saxutils import quoteattr

REPO_ROOT = Path(__file__).resolve().parents[2]
HARNESS_DIR = REPO_ROOT / "harness"
CORE_DIR = HARNESS_DIR / "core"
ROLES_DIR = HARNESS_DIR / "roles"
OVERRIDES_DIR = HARNESS_DIR / "overrides"
UPSTREAM_LOCK = HARNESS_DIR / "upstream-skills.lock.json"

GENERATED_HEADER = "# GENERATED FROM ai-harness (TayPark/ai-harness) - DO NOT EDIT DIRECTLY\n"
HOOK_MARKER = "# ai-harness-sync"
CLAUDE_GUARD_MARKER = "# ai-harness-guard"
CLAUDE_TELEMETRY_MARKER = "# ai-harness-telemetry"
ANTIGRAVITY_HOOK_KEY = "ai-harness-sync"
ANTIGRAVITY_GUARD_KEY = "ai-harness-guard"
ANTIGRAVITY_BUDGET_KEY = "ai-harness-budget"
ANTIGRAVITY_TELEMETRY_KEY = "ai-harness-telemetry"
DEFAULT_TTL_SECONDS = 10800  # 3 hours
DEFAULT_MAX_ITERATIONS = 60
MAX_BACKUPS = 10
PUBLIC_EXCLUDED_SKILLS = {"career-management", ".sdd-local"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def strip_jsonc(raw: str) -> str:
    """Remove // and /* */ comments outside JSON string literals."""
    out: list[str] = []
    i = 0
    n = len(raw)
    in_str = False
    escape = False
    while i < n:
        ch = raw[i]
        if in_str:
            out.append(ch)
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_str = False
            i += 1
            continue
        if ch == '"':
            in_str = True
            out.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and raw[i + 1] == "/":
            i += 2
            while i < n and raw[i] not in ("\n", "\r"):
                i += 1
            continue
        if ch == "/" and i + 1 < n and raw[i + 1] == "*":
            i += 2
            while i + 1 < n and not (raw[i] == "*" and raw[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def load_json_file(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    raw = path.read_text(encoding="utf-8")
    if not raw.strip():
        return {}
    data = json.loads(strip_jsonc(raw))
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path}")
    return data


def atomic_write_bytes(target: Path, content: bytes, mode: int | None = None) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=str(target.parent), prefix=f".{target.name}.tmp.")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        if mode is not None:
            os.chmod(tmp_path, mode)
        elif target.exists() and not target.is_symlink():
            os.chmod(tmp_path, stat.S_IMODE(target.stat().st_mode))
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def atomic_write_text(target: Path, content: str, mode: int | None = None) -> None:
    atomic_write_bytes(target, content.encode("utf-8"), mode=mode)


def atomic_write_json(target: Path, data: dict[str, Any], mode: int | None = None) -> None:
    atomic_write_text(target, json.dumps(data, indent=2, ensure_ascii=False) + "\n", mode=mode)


def host_specs(home: Path) -> dict[str, dict[str, Any]]:
    return {
        "gemini": {
            "config_dir": home / ".gemini" / "config",
            "root_instruction": home / ".gemini" / "config" / "AGENTS.md",
            "retired_files": [home / ".gemini" / "AGENTS.md"],
            "response_file": home / ".gemini" / "config" / "RESPONSE.md",
            "roles_dir": home / ".gemini" / "config" / "roles",
            "skills_dir": home / ".gemini" / "config" / "skills",
            "hooks_file": home / ".gemini" / "config" / "hooks.json",
            "hooks_kind": "antigravity",
            "extra_backup_files": [home / ".gemini" / "config" / "mcp_config.json"],
            "override": OVERRIDES_DIR / "gemini.md",
        },
        "claude": {
            "config_dir": home / ".claude",
            "root_instruction": home / ".claude" / "CLAUDE.md",
            "retired_files": [home / ".claude" / "AGENTS.md"],
            "response_file": home / ".claude" / "RESPONSE.md",
            "roles_dir": home / ".claude" / "roles",
            "skills_dir": home / ".claude" / "skills",
            "hooks_file": home / ".claude" / "settings.json",
            "hooks_kind": "claude",
            "extra_backup_files": [],
            "override": OVERRIDES_DIR / "claude.md",
        },
        "codex": {
            "config_dir": home / ".codex",
            "root_instruction": home / ".codex" / "AGENTS.md",
            "retired_files": [],
            "response_file": home / ".codex" / "RESPONSE.md",
            "roles_dir": home / ".codex" / "roles",
            "skills_dir": home / ".codex" / "skills",
            "hooks_file": home / ".codex" / "hooks.json",
            "hooks_kind": "codex",
            "extra_backup_files": [home / ".codex" / "config.toml"],
            "override": OVERRIDES_DIR / "codex.md",
        },
    }


def state_dir_for(home: Path) -> Path:
    return home / ".local" / "state" / "ai-harness"


def ensure_state_dir(home: Path) -> Path:
    sdir = state_dir_for(home)
    sdir.mkdir(parents=True, exist_ok=True)
    os.chmod(sdir, 0o700)
    return sdir


def backup_root_for(home: Path) -> Path:
    return home / ".ai-harness-backups"


def upstream_cache_for(home: Path) -> Path:
    return home / ".cache" / "ai-harness" / "upstream"


def discover_local_skills(repo_root: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    skills_root = repo_root / "skills"
    if not skills_root.is_dir():
        return found
    candidates = list(skills_root.glob("*")) + list(skills_root.glob("spec-driven-development/*/sdd-*"))
    for candidate in sorted(candidates):
        if not candidate.is_dir():
            continue
        if candidate.name in PUBLIC_EXCLUDED_SKILLS:
            continue
        if (candidate / "SKILL.md").is_file():
            found[candidate.name] = candidate.resolve()
    return found


def _git_rev_parse(repo: Path, rev: str, env: dict[str, str] | None = None) -> str | None:
    if not (repo / ".git").exists():
        return None
    try:
        out = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "--verify", "--quiet", f"{rev}^{{commit}}"],
            env=env,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=10,
        ).strip()
        return out.lower() or None
    except (subprocess.SubprocessError, OSError):
        return None


def _matches_pinned_sha(repo: Path, pinned_sha: str, env: dict[str, str] | None = None) -> bool:
    pin = pinned_sha.strip().lower()
    if not pin:
        return True
    head = _git_rev_parse(repo, "HEAD", env=env)
    if not head:
        return False
    if len(pin) == 40:
        return head == pin
    resolved = _git_rev_parse(repo, pin, env=env)
    return resolved is not None and head == resolved


def discover_upstream_skills(home: Path) -> dict[str, Path]:
    found: dict[str, Path] = {}
    if not UPSTREAM_LOCK.is_file():
        return found
    lock = load_json_file(UPSTREAM_LOCK)
    cache_root = upstream_cache_for(home)
    for entry in lock.get("skills", []):
        name = entry.get("name")
        subpath = entry.get("subpath", "")
        pinned_sha = entry.get("sha")
        if isinstance(pinned_sha, str):
            pinned_sha = pinned_sha.strip() or None
        if not name:
            continue
        repo_dir = cache_root / name
        if pinned_sha and not _matches_pinned_sha(repo_dir, pinned_sha):
            continue
        target = (repo_dir / subpath).resolve() if subpath else repo_dir.resolve()
        if (target / "SKILL.md").is_file():
            found[name] = target
    return found


def sync_upstream_repos(home: Path, quiet: bool = False) -> list[str]:
    warnings: list[str] = []
    if not UPSTREAM_LOCK.is_file():
        return warnings
    lock = load_json_file(UPSTREAM_LOCK)
    cache_root = upstream_cache_for(home)
    cache_root.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes -o ConnectTimeout=3"

    for entry in lock.get("skills", []):
        name = entry.get("name")
        url = entry.get("repo_url")
        ref = entry.get("ref", "main")
        pinned_sha = entry.get("sha")
        if isinstance(pinned_sha, str):
            pinned_sha = pinned_sha.strip() or None
        if not name or not url:
            continue
        dest = cache_root / name
        try:
            if not dest.exists():
                subprocess.run(
                    ["git", "clone", "--depth", "1", "--branch", ref, url, str(dest)],
                    env=env,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    text=True,
                    timeout=20,
                    check=True,
                )
            elif (dest / ".git").exists():
                if not (pinned_sha and _matches_pinned_sha(dest, pinned_sha, env=env)):
                    subprocess.run(
                        ["git", "-C", str(dest), "fetch", "--depth", "1", "origin", ref],
                        env=env,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.PIPE,
                        text=True,
                        timeout=15,
                        check=True,
                    )
                    if not pinned_sha:
                        subprocess.run(
                            ["git", "-C", str(dest), "reset", "--hard", f"origin/{ref}"],
                            env=env,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE,
                            text=True,
                            timeout=10,
                            check=True,
                        )
            if pinned_sha:
                if not _matches_pinned_sha(dest, pinned_sha, env=env):
                    if _git_rev_parse(dest, pinned_sha, env=env) is None:
                        fetch_pin = subprocess.run(
                            ["git", "-C", str(dest), "fetch", "--depth", "1", "origin", pinned_sha],
                            env=env,
                            stdout=subprocess.DEVNULL,
                            stderr=subprocess.PIPE,
                            text=True,
                            timeout=15,
                            check=False,
                        )
                        if fetch_pin.returncode != 0 or _git_rev_parse(dest, pinned_sha, env=env) is None:
                            if (dest / ".git" / "shallow").is_file():
                                subprocess.run(
                                    ["git", "-C", str(dest), "fetch", "--unshallow", "origin"],
                                    env=env,
                                    stdout=subprocess.DEVNULL,
                                    stderr=subprocess.PIPE,
                                    text=True,
                                    timeout=30,
                                    check=True,
                                )
                            else:
                                subprocess.run(
                                    ["git", "-C", str(dest), "fetch", "origin", ref],
                                    env=env,
                                    stdout=subprocess.DEVNULL,
                                    stderr=subprocess.PIPE,
                                    text=True,
                                    timeout=30,
                                    check=True,
                                )
                    subprocess.run(
                        ["git", "-C", str(dest), "checkout", "--force", "--quiet", pinned_sha],
                        env=env,
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.PIPE,
                        text=True,
                        timeout=10,
                        check=True,
                    )
                if not _matches_pinned_sha(dest, pinned_sha, env=env):
                    raise RuntimeError(f"HEAD does not match pinned sha {pinned_sha}")
        except (subprocess.SubprocessError, OSError, RuntimeError) as exc:
            msg = f"upstream sync skipped for {name}: {exc}"
            warnings.append(msg)
            if not quiet:
                print(f"[warn] {msg}", file=sys.stderr)
    return warnings


def cmd_backup(home: Path, quiet: bool = False) -> Path:
    broot = backup_root_for(home)
    broot.mkdir(parents=True, exist_ok=True)
    os.chmod(broot, 0o700)

    ts = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    bdir = broot / ts
    suffix = 1
    while bdir.exists():
        bdir = broot / f"{ts}-{suffix}"
        suffix += 1
    bdir.mkdir(parents=True, mode=0o700)
    os.chmod(bdir, 0o700)

    specs = host_specs(home)
    tracked_files: list[Path] = []
    for spec in specs.values():
        tracked_files.append(spec["root_instruction"])
        tracked_files.extend(spec["retired_files"])
        tracked_files.append(spec["response_file"])
        tracked_files.append(spec["hooks_file"])
        tracked_files.extend(spec["extra_backup_files"])

    file_records: list[dict[str, Any]] = []
    for path in tracked_files:
        rel = path.relative_to(home).as_posix()
        if path.is_symlink():
            file_records.append(
                {
                    "relpath": rel,
                    "kind": "symlink",
                    "symlink_target": os.readlink(path),
                }
            )
        elif path.is_file():
            dst = bdir / "files" / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, dst)
            os.chmod(dst, 0o600)
            file_records.append(
                {
                    "relpath": rel,
                    "kind": "file",
                    "mode": stat.S_IMODE(path.stat().st_mode),
                    "backup_relpath": (Path("files") / rel).as_posix(),
                }
            )
        else:
            file_records.append({"relpath": rel, "kind": "absent"})

    dir_inventories: dict[str, list[dict[str, Any]]] = {}
    for spec in specs.values():
        for d in (spec["skills_dir"], spec["roles_dir"]):
            d_rel = d.relative_to(home).as_posix()
            entries: list[dict[str, Any]] = []
            if d.is_dir():
                for child in sorted(d.iterdir()):
                    if child.is_symlink():
                        entries.append(
                            {
                                "name": child.name,
                                "kind": "symlink",
                                "symlink_target": os.readlink(child),
                            }
                        )
                    elif child.is_dir():
                        entries.append({"name": child.name, "kind": "dir"})
                    elif child.is_file():
                        entry: dict[str, Any] = {"name": child.name, "kind": "file"}
                        if d == spec["roles_dir"]:
                            rel_child = child.relative_to(home).as_posix()
                            dst = bdir / "files" / rel_child
                            dst.parent.mkdir(parents=True, exist_ok=True)
                            shutil.copyfile(child, dst)
                            os.chmod(dst, 0o600)
                            entry["mode"] = stat.S_IMODE(child.stat().st_mode)
                            entry["backup_relpath"] = (Path("files") / rel_child).as_posix()
                        entries.append(entry)
            dir_inventories[d_rel] = entries

    manifest = {
        "schema_version": "1.0",
        "created_at": datetime.datetime.now().isoformat(),
        "home": str(home),
        "files": file_records,
        "directories": dir_inventories,
    }
    atomic_write_json(bdir / "manifest.json", manifest, mode=0o600)

    # Enforce retention limit
    existing_backups = sorted(
        [p for p in broot.iterdir() if p.is_dir() and (p / "manifest.json").is_file()],
        key=lambda p: p.name,
    )
    for old in existing_backups[:-MAX_BACKUPS]:
        shutil.rmtree(old, ignore_errors=True)

    if not quiet:
        print(f"[backup] created {bdir} ({len(file_records)} tracked paths)")
    return bdir


def cmd_restore(home: Path, target_ts: str, quiet: bool = False) -> Path:
    broot = backup_root_for(home)
    if not broot.is_dir():
        raise SystemExit(f"No backups directory found at {broot}")

    if target_ts == "latest":
        candidates = sorted(
            [p for p in broot.iterdir() if p.is_dir() and (p / "manifest.json").is_file()],
            key=lambda p: p.name,
        )
        if not candidates:
            raise SystemExit(f"No backups available in {broot}")
        bdir = candidates[-1]
    else:
        if "/" in target_ts or "\\" in target_ts or ".." in target_ts or not target_ts.strip():
            raise SystemExit(f"Invalid backup timestamp: {target_ts!r}")
        bdir = broot / target_ts
        if bdir.resolve().parent != broot.resolve():
            raise SystemExit(f"Backup path escapes backup root: {bdir}")
        if not (bdir / "manifest.json").is_file():
            raise SystemExit(f"Backup not found: {bdir}")

    manifest = load_json_file(bdir / "manifest.json")

    # 1. Remove newly created managed artifacts not present in original directory inventory
    state_manifest_path = state_dir_for(home) / "manifest.json"
    orig_dir_names: dict[str, set[str]] = {
        d_rel: {e["name"] for e in entries}
        for d_rel, entries in manifest.get("directories", {}).items()
    }
    if state_manifest_path.is_file():
        smanifest = load_json_file(state_manifest_path)
        for rel in smanifest.get("managed_symlinks", []):
            p = home / rel
            parent_rel = p.parent.relative_to(home).as_posix()
            if p.name not in orig_dir_names.get(parent_rel, set()) and (p.is_symlink() or p.is_file()):
                p.unlink(missing_ok=True)
        for rel in smanifest.get("managed_role_files", []):
            p = home / rel
            parent_rel = p.parent.relative_to(home).as_posix()
            if p.name not in orig_dir_names.get(parent_rel, set()) and p.is_file():
                p.unlink(missing_ok=True)
                if p.parent.is_dir() and not any(p.parent.iterdir()):
                    p.parent.rmdir()

    # 2. Restore original directory symlinks and backed-up regular files
    for d_rel, entries in manifest.get("directories", {}).items():
        d_path = home / d_rel
        for entry in entries:
            if entry["kind"] == "symlink":
                link_path = d_path / entry["name"]
                d_path.mkdir(parents=True, exist_ok=True)
                if link_path.is_symlink() or link_path.is_file():
                    link_path.unlink(missing_ok=True)
                if not link_path.exists():
                    os.symlink(entry["symlink_target"], link_path)
            elif entry["kind"] == "file" and entry.get("backup_relpath"):
                src = bdir / entry["backup_relpath"]
                if src.is_file():
                    dst = d_path / entry["name"]
                    d_path.mkdir(parents=True, exist_ok=True)
                    if dst.is_symlink():
                        dst.unlink(missing_ok=True)
                    atomic_write_bytes(dst, src.read_bytes(), mode=entry.get("mode"))

    # 3. Restore tracked files
    for rec in manifest.get("files", []):
        dst = home / rec["relpath"]
        kind = rec["kind"]
        if kind == "absent":
            if dst.is_symlink() or dst.is_file():
                dst.unlink(missing_ok=True)
        elif kind == "symlink":
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.is_symlink() or dst.is_file():
                dst.unlink(missing_ok=True)
            os.symlink(rec["symlink_target"], dst)
        elif kind == "file":
            src = bdir / rec["backup_relpath"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            if dst.is_symlink():
                dst.unlink(missing_ok=True)
            atomic_write_bytes(dst, src.read_bytes(), mode=rec.get("mode"))

    if not quiet:
        print(f"[restore] restored snapshot {bdir.name}")
    return bdir


def render_template(text: str, home: Path, host_roles_dir: Path) -> str:
    return (
        text.replace("{{HOME}}", str(home))
        .replace("{{REPO_DIR}}", str(REPO_ROOT))
        .replace("{{HOST_ROLES_DIR}}", str(host_roles_dir))
    )


def build_root_instruction(spec: dict[str, Any], home: Path) -> str:
    parts = [
        GENERATED_HEADER,
        (CORE_DIR / "AGENTS.md").read_text(encoding="utf-8").strip(),
        (CORE_DIR / "RESPONSE.md").read_text(encoding="utf-8").strip(),
        spec["override"].read_text(encoding="utf-8").strip(),
    ]
    combined = "\n\n---\n\n".join(parts) + "\n"
    return render_template(combined, home, spec["roles_dir"])


def _telemetry_enabled() -> bool:
    return os.environ.get("AI_HARNESS_TELEMETRY") == "1"


def merge_host_hook(spec: dict[str, Any], home: Path) -> None:
    hooks_file: Path = spec["hooks_file"]
    kind: str = spec["hooks_kind"]
    script_path = Path(__file__).resolve()
    data = load_json_file(hooks_file)

    q_script = shlex.quote(str(script_path))
    q_home = shlex.quote(str(home))
    if kind == "antigravity":
        sync_cmd = f"python3 {q_script} hook-sync --json --home {q_home} {HOOK_MARKER}"
        guard_cmd = f"python3 {q_script} hook-guard --host antigravity --home {q_home}"
        budget_pre_cmd = f"python3 {q_script} hook-budget --event PreInvocation --home {q_home}"
        budget_stop_cmd = f"python3 {q_script} hook-budget --event Stop --home {q_home}"
        telemetry_post_cmd = f"python3 {q_script} hook-telemetry --event PostToolUse --host antigravity --home {q_home}"
        telemetry_stop_cmd = f"python3 {q_script} hook-telemetry --event Stop --host antigravity --home {q_home}"
        data[ANTIGRAVITY_HOOK_KEY] = {
            "enabled": True,
            "SessionStart": [
                {
                    "type": "command",
                    "command": sync_cmd,
                    "timeout": 5,
                }
            ],
        }
        data[ANTIGRAVITY_GUARD_KEY] = {
            "enabled": True,
            "PreToolUse": [
                {
                    "matcher": ".*",
                    "hooks": [
                        {
                            "type": "command",
                            "command": guard_cmd,
                            "timeout": 5,
                        }
                    ],
                }
            ],
        }
        data[ANTIGRAVITY_BUDGET_KEY] = {
            "enabled": True,
            "PreInvocation": [
                {
                    "type": "command",
                    "command": budget_pre_cmd,
                    "timeout": 5,
                }
            ],
            "Stop": [
                {
                    "type": "command",
                    "command": budget_stop_cmd,
                    "timeout": 5,
                }
            ],
        }
        if _telemetry_enabled():
            data[ANTIGRAVITY_TELEMETRY_KEY] = {
                "enabled": True,
                "PostToolUse": [
                    {
                        "matcher": ".*",
                        "hooks": [
                            {
                                "type": "command",
                                "command": telemetry_post_cmd,
                                "timeout": 5,
                            }
                        ],
                    }
                ],
                "Stop": [
                    {
                        "command": telemetry_stop_cmd,
                        "timeout": 5,
                        "type": "command",
                    }
                ],
            }
        else:
            data.pop(ANTIGRAVITY_TELEMETRY_KEY, None)
        atomic_write_json(hooks_file, data)
        return

    hooks_obj = data.setdefault("hooks", {})
    if not isinstance(hooks_obj, dict):
        hooks_obj = {}
        data["hooks"] = hooks_obj

    def upsert_hook_group(event_name: str, marker: str, new_group: dict[str, Any]) -> None:
        groups = hooks_obj.setdefault(event_name, [])
        if not isinstance(groups, list):
            groups = []
            hooks_obj[event_name] = groups
        for idx, group in enumerate(groups):
            if isinstance(group, dict):
                inner = group.get("hooks", [])
                if isinstance(inner, list) and any(
                    isinstance(h, dict) and marker in str(h.get("command", ""))
                    for h in inner
                ):
                    groups[idx] = new_group
                    return
        groups.append(new_group)

    cmd = f"python3 {q_script} hook-sync --home {q_home} {HOOK_MARKER}"
    upsert_hook_group(
        "SessionStart",
        HOOK_MARKER,
        {
            "hooks": [
                {
                    "type": "command",
                    "command": cmd,
                    "timeout": 5,
                }
            ]
        },
    )

    if kind == "claude":
        guard_cmd = f"python3 {q_script} hook-guard --host claude --home {q_home} {CLAUDE_GUARD_MARKER}"
        telemetry_stop_cmd = (
            f"python3 {q_script} hook-telemetry --event Stop --host claude --home {q_home} {CLAUDE_TELEMETRY_MARKER}"
        )
        upsert_hook_group(
            "PreToolUse",
            CLAUDE_GUARD_MARKER,
            {
                "matcher": ".*",
                "hooks": [
                    {
                        "type": "command",
                        "command": guard_cmd,
                        "timeout": 5,
                    }
                ],
            },
        )
        if _telemetry_enabled():
            upsert_hook_group(
                "Stop",
                CLAUDE_TELEMETRY_MARKER,
                {
                    "hooks": [
                        {
                            "type": "command",
                            "command": telemetry_stop_cmd,
                            "timeout": 5,
                        }
                    ],
                },
            )
        else:
            stop_groups = hooks_obj.get("Stop")
            if isinstance(stop_groups, list):
                hooks_obj["Stop"] = [
                    g
                    for g in stop_groups
                    if not (
                        isinstance(g, dict)
                        and isinstance(g.get("hooks"), list)
                        and any(
                            isinstance(h, dict) and CLAUDE_TELEMETRY_MARKER in str(h.get("command", ""))
                            for h in g["hooks"]
                        )
                    )
                ]

    atomic_write_json(hooks_file, data)


def cmd_sync(home: Path, skip_hooks: bool = False, quiet: bool = False) -> dict[str, Any]:
    sdir = state_dir_for(home)
    sdir.mkdir(parents=True, exist_ok=True)
    prev_manifest = load_json_file(sdir / "manifest.json")
    prev_symlinks = set(prev_manifest.get("managed_symlinks", []))
    prev_role_files = set(prev_manifest.get("managed_role_files", []))

    specs = host_specs(home)
    desired_skills = discover_local_skills(REPO_ROOT)
    for uname, upath in discover_upstream_skills(home).items():
        desired_skills.setdefault(uname, upath)

    role_sources: list[Path] = sorted(ROLES_DIR.glob("*.md")) + [
        CORE_DIR / "CONTRACTS.md",
        CORE_DIR / "ROUTING.md",
        CORE_DIR / "TOOLCHAIN.md",
    ]
    if (CORE_DIR / "MEMORY.md").is_file():
        role_sources.append(CORE_DIR / "MEMORY.md")

    new_managed_symlinks: set[str] = set()
    new_managed_role_files: set[str] = set()
    skipped_real_dirs: list[str] = []

    response_text = (CORE_DIR / "RESPONSE.md").read_text(encoding="utf-8")

    for host_name, spec in specs.items():
        spec["config_dir"].mkdir(parents=True, exist_ok=True)

        # 1. Compile root instruction file atomically
        compiled = build_root_instruction(spec, home)
        atomic_write_text(spec["root_instruction"], compiled)

        # 2. Write local copy of RESPONSE.md (sandbox-safe)
        atomic_write_text(spec["response_file"], GENERATED_HEADER + "\n" + response_text)

        # 3. Retire duplicate files (e.g. ~/.claude/AGENTS.md)
        for retired in spec["retired_files"]:
            if retired.is_symlink() or retired.is_file():
                retired.unlink(missing_ok=True)

        # 4. Copy managed roles/ + CONTRACTS.md + ROUTING.md into host directory
        roles_dst: Path = spec["roles_dir"]
        roles_dst.mkdir(parents=True, exist_ok=True)
        for src in role_sources:
            dst = roles_dst / src.name
            rendered = render_template(src.read_text(encoding="utf-8"), home, roles_dst)
            atomic_write_text(dst, GENERATED_HEADER + "\n" + rendered)
            new_managed_role_files.add(dst.relative_to(home).as_posix())

        # 5. Symlink skills cleanly without clobbering real local directories
        skills_dst: Path = spec["skills_dir"]
        skills_dst.mkdir(parents=True, exist_ok=True)
        for child in list(skills_dst.iterdir()):
            if child.is_symlink() and not child.exists():
                raw_target = Path(os.readlink(child))
                if str(raw_target).startswith(str(REPO_ROOT) + os.sep):
                    child.unlink(missing_ok=True)
        for skill_name, skill_src in sorted(desired_skills.items()):
            link_path = skills_dst / skill_name
            rel = link_path.relative_to(home).as_posix()
            if link_path.is_symlink():
                current_target = Path(os.readlink(link_path))
                if current_target != skill_src:
                    link_path.unlink()
                    os.symlink(skill_src, link_path)
                new_managed_symlinks.add(rel)
            elif link_path.exists():
                skipped_real_dirs.append(rel)
            else:
                os.symlink(skill_src, link_path)
                new_managed_symlinks.add(rel)

        # 6. Merge SessionStart hooks non-destructively
        if not skip_hooks:
            merge_host_hook(spec, home)

    # 7. Prune stale managed symlinks and role files
    for stale_rel in sorted(prev_symlinks - new_managed_symlinks):
        stale_path = home / stale_rel
        if stale_path.is_symlink():
            stale_path.unlink(missing_ok=True)
    for stale_rel in sorted(prev_role_files - new_managed_role_files):
        stale_path = home / stale_rel
        if stale_path.is_file():
            stale_path.unlink(missing_ok=True)

    new_manifest = {
        "schema_version": "1.0",
        "updated_at": datetime.datetime.now().isoformat(),
        "repo_root": str(REPO_ROOT),
        "managed_symlinks": sorted(new_managed_symlinks),
        "managed_role_files": sorted(new_managed_role_files),
        "skipped_real_dirs": sorted(skipped_real_dirs),
    }
    atomic_write_json(sdir / "manifest.json", new_manifest)

    if not quiet:
        print(
            f"[sync] updated 3 hosts | skills={len(desired_skills)} | "
            f"managed_links={len(new_managed_symlinks)} | skipped_real_dirs={len(skipped_real_dirs)}"
        )
    return new_manifest


def repo_venv_python(repo: Path) -> Path | None:
    local = repo / ".venv/bin/python"
    if local.is_file():
        return local
    if not (repo / ".git").exists():
        return None
    try:
        common = subprocess.check_output(
            ["git", "-C", str(repo), "rev-parse", "--git-common-dir"],
            stderr=subprocess.DEVNULL, text=True, timeout=10,
        ).strip()
    except (subprocess.SubprocessError, OSError):
        return None
    shared = (repo / common).resolve().parent / ".venv/bin/python"
    return shared if shared.is_file() else None


def validate_public_repo() -> tuple[bool, str]:
    validator = REPO_ROOT / "scripts" / "validate_public_package.py"
    if not validator.is_file():
        return True, "validator not present"
    exe = str(repo_venv_python(REPO_ROOT) or sys.executable)
    proc = subprocess.run(
        [exe, str(validator)],
        cwd=str(REPO_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=30,
    )
    return proc.returncode == 0, proc.stdout.strip()


def run_hook_sync_worker(home: Path) -> int:
    sdir = state_dir_for(home)
    sdir.mkdir(parents=True, exist_ok=True)
    lock_path = sdir / ".sync.lock"
    with open(lock_path, "w", encoding="utf-8") as lock_file:
        try:
            fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 0

        (sdir / ".last_sync").write_text(str(int(time.time())), encoding="utf-8")
        if not (REPO_ROOT / ".git").exists():
            return 0

        env = os.environ.copy()
        env["GIT_TERMINAL_PROMPT"] = "0"
        env["GIT_SSH_COMMAND"] = "ssh -o BatchMode=yes -o ConnectTimeout=2"

        try:
            branch = subprocess.check_output(
                ["git", "-C", str(REPO_ROOT), "rev-parse", "--abbrev-ref", "HEAD"],
                env=env,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=3,
            ).strip()
            if branch not in ("main", "master"):
                return 0

            dirty = subprocess.check_output(
                ["git", "-C", str(REPO_ROOT), "status", "--porcelain"],
                env=env,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=3,
            ).strip()
            if dirty:
                return 0

            before_head = subprocess.check_output(
                ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
                env=env,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=3,
            ).strip()

            subprocess.run(
                ["git", "-C", str(REPO_ROOT), "pull", "--ff-only", "--quiet"],
                env=env,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=8,
                check=False,
            )

            after_head = subprocess.check_output(
                ["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
                env=env,
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=3,
            ).strip()

            if after_head != before_head:
                ok, _ = validate_public_repo()
                if ok:
                    cmd_sync(home, skip_hooks=False, quiet=True)
        except (subprocess.SubprocessError, OSError):
            return 0
    return 0


def cmd_hook_sync(home: Path, emit_json: bool, ttl: int, worker: bool) -> int:
    if worker:
        return run_hook_sync_worker(home)

    # Consume stdin safely without blocking if attached to a tty
    if not sys.stdin.isatty():
        try:
            sys.stdin.read(65536)
        except OSError:
            pass

    if os.environ.get("AI_HARNESS_NO_SYNC") == "1":
        if emit_json:
            print("{}")
        return 0

    sdir = state_dir_for(home)
    sdir.mkdir(parents=True, exist_ok=True)
    last_sync_file = sdir / ".last_sync"
    now = int(time.time())
    should_sync = True
    if last_sync_file.is_file():
        try:
            last_ts = int(last_sync_file.read_text(encoding="utf-8").strip())
            if now - last_ts < ttl:
                should_sync = False
        except ValueError:
            should_sync = True

    if should_sync:
        lock_path = sdir / ".sync.lock"
        try:
            with open(lock_path, "w", encoding="utf-8") as lf:
                fcntl.flock(lf.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
            subprocess.Popen(
                [sys.executable, str(Path(__file__).resolve()), "hook-sync", "--worker", "--home", str(home)],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                start_new_session=True,
            )
        except (BlockingIOError, OSError):
            pass

    if emit_json:
        print("{}")
    return 0


PACKET_MAX_BYTES = 4096
BANNED_GEMINI_MODEL_SUBSTR = "gemini-3.8-flash"
BANNED_GEMINI_MODEL_EXACT = frozenset({"flash", "flash_lite"})
HOOK_STDIN_MAX = 262144
BUDGET_STATE_MAX_ENTRIES = 500
TRACES_MAX_BYTES = 10 * 1024 * 1024
TRACES_MAX_ROTATIONS = 3
TRACE_ARG_MAX_CHARS = 1024
TRACE_KEY_ARG_MAX_CHARS = 2048
SECRET_TEXT_RE = re.compile(
    r"(?<![\w\\])\.env(?!\.example(?![\w.-]))(?:\.[\w-]+)?(?![\w])|(?<![\w])\.ssh(?![\w])|id_rsa|id_ed25519|\.pem(?![\w])|\.key(?![\w])"
)
SHELL_SPLIT_RE = re.compile(r"[;&|()<>\s'\"`]+")
CACHE_COHORTS = {"ro", "rw", "verify", "none"}
STOP_REASONS = {
    "completed",
    "max_iterations",
    "max_duration",
    "max_tokens",
    "max_cost",
    "two_strike_halt",
    "scope_violation",
    "consent_required",
    "env_blocked",
}
BUDGET_INT_FIELDS = ("max_iterations", "max_duration_s", "max_tokens")
BUDGET_FLOAT_FIELDS = ("max_cost_usd",)
SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
DEFAULT_FREEZE_MAX_BYTES = 524288
VOLATILE_PATTERNS = (
    re.compile(r"\b20\d{2}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?\b"),
    re.compile(r"\b(?:current_time|attempt_count|retry_count)\b"),
)
DESTRUCTIVE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("destructive fs (rm -rf)", re.compile(r"\brm\s+(?:-[a-zA-Z]*r[a-zA-Z]*f|-[a-zA-Z]*f[a-zA-Z]*r|-r\s+-f|-f\s+-r)\b")),
    ("destructive git (git push)", re.compile(r"\bgit\b[^;&|\n]*\bpush\b")),
    ("destructive git (git reset --hard)", re.compile(r"\bgit\b[^;&|\n]*\breset\b[^;&|\n]*--hard\b")),
    ("destructive git (git branch -D)", re.compile(r"\bgit\b[^;&|\n]*\bbranch\b[^;&|\n]*-D\b")),
    ("destructive git (gh pr merge)", re.compile(r"\bgh\s+pr\s+merge\b")),
    ("destructive db DDL/DML", re.compile(r"\b(?:DROP\s+|TRUNCATE\s+|ALTER\s+TABLE\b|DELETE\s+FROM\b)", re.IGNORECASE)),
    ("infra mutation (kubectl)", re.compile(r"\bkubectl\s+")),
    ("infra mutation (terraform apply/destroy)", re.compile(r"\bterraform\s+(?:apply|destroy)\b")),
    ("infra mutation (aws)", re.compile(r"\baws\s+")),
    ("infra mutation (gcloud)", re.compile(r"\bgcloud\s+")),
    ("harness bypass env", re.compile(r"\bAI_HARNESS_(?:NO_HOOKS|HOOK_MODE)\b")),
    ("gate override", re.compile(r"--allow-gate-edit\b|\bGate-Edit:")),
)
WRITE_TOOL_SUBSTRS = ("write", "edit", "replace", "patch", "delete", "remove", "create")
SHELL_MUTATION_RE = re.compile(r"(?:>>?|\b(?:tee|rm|mv|cp|chmod|truncate)\b|\bsed\s+-i\b)")
SQL_WRITE_RE = re.compile(
    r"\b(?:INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|DROP\s+(?:TABLE|DATABASE|SCHEMA|INDEX)|"
    r"ALTER\s+TABLE|TRUNCATE\s+TABLE|MERGE\s+INTO|GRANT\s+|REVOKE\s+)\b",
    re.I,
)
HTTP_WRITE_RE = re.compile(r"(?:-X|--request)\s*['\"]?(?:POST|PUT|PATCH|DELETE)\b", re.I)
URL_HOST_RE = re.compile(r"https?://([A-Za-z0-9.-]+)")


def load_read_only_policy(cwd: Path | None = None) -> dict[str, Any]:
    """Load read-only collection policy and active project/env overrides."""
    base = (cwd or Path.cwd()).resolve()
    policy_file = base / ".ai-harness" / "read-only-policy.json"
    file_cfg: dict[str, Any] = {}
    if policy_file.is_file():
        try:
            loaded = load_json_file(policy_file)
            if isinstance(loaded, dict):
                file_cfg = loaded
        except (OSError, ValueError):
            file_cfg = {}

    enabled = os.environ.get("AI_HARNESS_READ_ONLY") == "1" or file_cfg.get("mode") == "read_only"
    active_scopes: set[str] = set()
    allow_http_post_hosts: set[str] = set()
    allow_write_tools: set[str] = set()
    reasons: list[str] = []

    ov = file_cfg.get("override")
    if isinstance(ov, dict) and ov.get("reason"):
        expires_on = str(ov.get("expires_on") or "").strip()
        today = datetime.date.today().isoformat()
        valid_expiry = bool(re.fullmatch(r"\d{4}-\d{2}-\d{2}", expires_on)) and expires_on >= today
        if valid_expiry:
            for s in ov.get("scopes") or []:
                if isinstance(s, str) and s.strip():
                    active_scopes.add(s.strip())
            for h in ov.get("allow_http_post_hosts") or []:
                if isinstance(h, str) and h.strip():
                    allow_http_post_hosts.add(h.strip().lower())
            for t in ov.get("allow_write_tools") or []:
                if isinstance(t, str) and t.strip():
                    allow_write_tools.add(t.strip().lower())
            reasons.append(str(ov["reason"]).strip())

    env_ov = os.environ.get("AI_HARNESS_RO_OVERRIDE", "").strip()
    if env_ov:
        for item in env_ov.split(","):
            token = item.strip()
            if not token:
                continue
            if ":" in token:
                scope, reason = token.split(":", 1)
                if scope.strip():
                    active_scopes.add(scope.strip())
                if reason.strip():
                    reasons.append(reason.strip())
            else:
                active_scopes.add(token)

    return {
        "enabled": enabled,
        "scopes": sorted(active_scopes),
        "allow_http_post_hosts": sorted(allow_http_post_hosts),
        "allow_write_tools": sorted(allow_write_tools),
        "reason": "; ".join(reasons),
    }
PROTECTED_SCRIPT_NAMES = frozenset(
    {
        "check_test_gaming.py",
        "deploy-and-sync.py",
        "eval_trajectory.py",
        "validate_public_package.py",
    }
)
PATH_ARG_KEYS = {
    "path",
    "file",
    "file_path",
    "filepath",
    "targetfile",
    "absolutepath",
    "directorypath",
    "searchpath",
    "targetdirectory",
    "cwd",
    "output",
    "input",
    "target",
    "source",
    "src",
    "dst",
}
COMMAND_ARG_KEYS = {"commandline", "command", "cmd", "script", "sql", "query"}
SECRET_KEY_SUBSTRS = (
    "api_key",
    "apikey",
    "token",
    "secret",
    "password",
    "passwd",
    "authorization",
    "cookie",
    "private_key",
    "credential",
)
SECRET_VALUE_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{12,}\b"), "[REDACTED]"),
    (re.compile(r"\bgh[pousr]_[A-Za-z0-9]{16,}\b"), "[REDACTED]"),
    (re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED]"),
    (re.compile(r"\bAIza[0-9A-Za-z\-_]{20,}\b"), "[REDACTED]"),
    (re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}\b"), "[REDACTED]"),
    (re.compile(r"((?:API_KEY|SECRET|TOKEN|PASSWORD|PASSWD|PRIVATE_KEY)\s*=\s*)[^\s\"'&;]+", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"-----BEGIN [A-Z ]+PRIVATE KEY-----[\s\S]*?-----END [A-Z ]+PRIVATE KEY-----"), "[REDACTED]"),
)
PERSONAL_PATH_RE = re.compile(r"(?:/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+|[A-Za-z]:\\Users\\[^\\\s]+)")
MEMORY_REQUIRED_FIELDS = ("provenance", "refs", "confidence", "last_confirmed_at", "ttl_days")
MEMORY_INDEX_MAX_BYTES = 2048
_MEMORY_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
_MEMORY_REF_SUFFIX_RE = re.compile(r"(?:#.*|:\d+(?:-\d+)?)$")


def _strip_yaml_scalar(raw: str) -> str:
    val = raw.strip()
    if len(val) >= 2 and val[0] == val[-1] and val[0] in ("'", '"'):
        return val[1:-1].strip()
    return val


def _parse_frontmatter(text: str) -> tuple[dict[str, Any] | None, str | None]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if not lines or lines[0].strip() != "---":
        return None, "missing opening YAML frontmatter delimiter '---'"
    end_idx: int | None = None
    for idx in range(1, len(lines)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None, "missing closing YAML frontmatter delimiter '---'"

    data: dict[str, Any] = {}
    current_list_key: str | None = None
    for lineno, raw_line in enumerate(lines[1:end_idx], start=2):
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if raw_line.lstrip().startswith("- ") and current_list_key is not None:
            item = _strip_yaml_scalar(raw_line.lstrip()[2:])
            data[current_list_key].append(item)
            continue
        if ":" not in raw_line:
            return None, f"invalid frontmatter line {lineno}: {raw_line!r}"
        key, rest = raw_line.split(":", 1)
        key = key.strip()
        if not key:
            return None, f"empty frontmatter key at line {lineno}"
        rest_s = rest.strip()
        current_list_key = None
        if not rest_s:
            data[key] = []
            current_list_key = key
        elif rest_s.startswith("[") and rest_s.endswith("]"):
            inner = rest_s[1:-1].strip()
            data[key] = [_strip_yaml_scalar(p) for p in inner.split(",") if _strip_yaml_scalar(p)] if inner else []
        else:
            data[key] = _strip_yaml_scalar(rest_s)
    return data, None


def _check_memory_text_hygiene(rel_posix: str, text: str, errors: list[str]) -> None:
    for lineno, line in enumerate(text.splitlines(), start=1):
        if "pragma: allowlist secret" in line:
            continue
        if PERSONAL_PATH_RE.search(line):
            errors.append(f"{rel_posix}:{lineno}: personal absolute path found")
        if SECRET_TEXT_RE.search(line) or any(pat.search(line) for pat, _ in SECRET_VALUE_PATTERNS):
            errors.append(f"{rel_posix}:{lineno}: potential secret found")


def _read_contained_utf8(path: Path, root: Path, rel_posix: str, errors: list[str]) -> str | None:
    if path.is_symlink() and not path.resolve().is_relative_to(root):
        errors.append(f"{rel_posix}: symlink escapes repository root")
        return None
    if not path.resolve().is_relative_to(root):
        errors.append(f"{rel_posix}: path escapes repository root")
        return None
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        errors.append(f"{rel_posix}: unreadable UTF-8 file ({exc})")
        return None


def verify_memory(
    repo_root: Path,
    *,
    today: datetime.date | None = None,
    strict_ttl: bool = False,
    check_handoffs: bool = True,
) -> tuple[bool, list[str], list[str], dict[str, Any]]:
    root = repo_root.resolve()
    check_date = today or datetime.date.today()
    errors: list[str] = []
    warnings: list[str] = []
    stale_files: list[str] = []
    memory_files = 0
    handoff_files = 0

    memory_dir = root / ".ai-harness" / "memory"
    if memory_dir.is_dir():
        index_file = memory_dir / "INDEX.md"
        if index_file.exists() or index_file.is_symlink():
            rel_idx = index_file.relative_to(root).as_posix()
            idx_text = _read_contained_utf8(index_file, root, rel_idx, errors)
            if idx_text is not None:
                size_b = len(index_file.read_bytes())
                if size_b > MEMORY_INDEX_MAX_BYTES:
                    errors.append(f"{rel_idx}: size {size_b} bytes exceeds {MEMORY_INDEX_MAX_BYTES} byte limit")
                _check_memory_text_hygiene(rel_idx, idx_text, errors)

        has_git = (root / ".git").exists()
        for md in sorted(memory_dir.rglob("*.md")):
            if md.name == "INDEX.md":
                continue
            memory_files += 1
            rel_posix = md.relative_to(root).as_posix()
            text = _read_contained_utf8(md, root, rel_posix, errors)
            if text is None:
                continue
            _check_memory_text_hygiene(rel_posix, text, errors)
            fm, fm_err = _parse_frontmatter(text)
            if fm is None:
                errors.append(f"{rel_posix}: {fm_err}")
                continue

            for field in MEMORY_REQUIRED_FIELDS:
                if field not in fm:
                    errors.append(f"{rel_posix}: missing required frontmatter field '{field}'")

            if "provenance" in fm and (not isinstance(fm["provenance"], str) or not fm["provenance"].strip()):
                errors.append(f"{rel_posix}: 'provenance' must be a non-empty string")
            if "confidence" in fm and not str(fm["confidence"]).strip():
                errors.append(f"{rel_posix}: 'confidence' must be non-empty")

            confirmed_date: datetime.date | None = None
            if "last_confirmed_at" in fm:
                try:
                    confirmed_date = datetime.date.fromisoformat(str(fm["last_confirmed_at"]).strip())
                except ValueError:
                    errors.append(f"{rel_posix}: invalid ISO date for 'last_confirmed_at': {fm['last_confirmed_at']!r}")

            ttl_int: int | None = None
            if "ttl_days" in fm:
                try:
                    ttl_int = int(str(fm["ttl_days"]).strip())
                    if ttl_int <= 0:
                        raise ValueError("non-positive")
                except ValueError:
                    errors.append(f"{rel_posix}: 'ttl_days' must be a positive integer: {fm['ttl_days']!r}")
                    ttl_int = None

            if confirmed_date is not None and ttl_int is not None:
                if check_date > confirmed_date + datetime.timedelta(days=ttl_int):
                    stale_files.append(rel_posix)
                    msg = f"{rel_posix}: stale memory (last_confirmed_at={confirmed_date.isoformat()}, ttl_days={ttl_int})"
                    if strict_ttl:
                        errors.append(msg)
                    else:
                        warnings.append(msg)

            if "refs" in fm:
                raw_refs = fm["refs"]
                if isinstance(raw_refs, str):
                    refs_list = [raw_refs] if raw_refs.strip() else []
                elif isinstance(raw_refs, list):
                    refs_list = [str(r).strip() for r in raw_refs if str(r).strip()]
                else:
                    refs_list = []
                if not refs_list:
                    errors.append(f"{rel_posix}: 'refs' must be a non-empty list")
                for raw_ref in refs_list:
                    ref_target = _MEMORY_REF_SUFFIX_RE.sub("", raw_ref).strip()
                    if not ref_target or ".." in Path(ref_target).parts or ref_target.startswith("/") or PERSONAL_PATH_RE.search(ref_target):
                        errors.append(f"{rel_posix}: invalid or non-portable ref {raw_ref!r}")
                        continue
                    if _MEMORY_COMMIT_RE.fullmatch(ref_target):
                        if has_git:
                            res = subprocess.run(
                                ["git", "-C", str(root), "cat-file", "-e", f"{ref_target}^{{commit}}"],
                                capture_output=True,
                                text=True,
                                check=False,
                            )
                            if res.returncode != 0:
                                errors.append(f"{rel_posix}: broken commit ref {raw_ref!r}")
                    else:
                        cand = (root / ref_target).resolve()
                        if not cand.is_relative_to(root) or not cand.exists():
                            errors.append(f"{rel_posix}: broken path ref {raw_ref!r}")

    if check_handoffs:
        handoffs_dir = root / ".ai-harness" / "handoffs"
        if handoffs_dir.is_dir():
            for md in sorted(handoffs_dir.rglob("*.md")):
                handoff_files += 1
                rel_posix = md.relative_to(root).as_posix()
                text = _read_contained_utf8(md, root, rel_posix, errors)
                if text is not None:
                    _check_memory_text_hygiene(rel_posix, text, errors)

    summary = {
        "memory_files": memory_files,
        "handoff_files": handoff_files,
        "stale_files": stale_files,
    }
    return len(errors) == 0, errors, warnings, summary


def _is_secret_path(path: Path) -> bool:
    name = path.name
    if name == ".env.example":
        return False
    if name == ".env" or name.startswith(".env."):
        return True
    if name.endswith(".pem") or name.endswith(".key"):
        return True
    if name == "id_rsa" or name.startswith("id_rsa.") or name == "id_ed25519" or name.startswith("id_ed25519."):
        return True
    if ".ssh" in path.parts:
        return True
    return False


def _is_write_tool(tool_name: str) -> bool:
    low = tool_name.strip().lower()
    return bool(low) and any(sub in low for sub in WRITE_TOOL_SUBSTRS)


def _is_protected_harness_path(path: Path) -> bool:
    parts = path.parts
    name = path.name
    posix = path.as_posix()
    if name == "hooks.json":
        return True
    if ".claude" in parts and name in ("settings.json", "settings.local.json"):
        return True
    if posix.startswith("harness/scripts/") or "/harness/scripts/" in posix:
        return True
    if name in PROTECTED_SCRIPT_NAMES:
        return True
    try:
        resolved = path.expanduser().resolve()
        for rel in (
            Path("harness/scripts"),
            Path("scripts"),
            Path("skills/evaluate-with-rubric/scripts"),
            Path(".github"),
        ):
            root = (REPO_ROOT / rel).resolve()
            if resolved == root or root in resolved.parents:
                return True
    except OSError:
        pass
    return False


def normalize_hook_event(event: dict[str, Any], host: str = "antigravity") -> dict[str, Any]:
    norm = dict(event)
    if host == "claude" or ("tool_name" in norm and "toolCall" not in norm):
        if "toolCall" not in norm and ("tool_name" in norm or "tool_input" in norm):
            t_input = norm.get("tool_input")
            norm["toolCall"] = {
                "name": norm.get("tool_name"),
                "args": t_input if isinstance(t_input, dict) else {},
            }
        if "conversationId" not in norm and norm.get("session_id") is not None:
            norm["conversationId"] = norm["session_id"]
    norm.setdefault("host", host)
    return norm


def format_guard_response(result: dict[str, Any], host: str = "antigravity") -> dict[str, Any]:
    if host != "claude":
        return result
    decision = result.get("decision", "allow")
    if decision == "allow":
        return {}
    mapped = "deny" if decision == "deny" else "ask"
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": mapped,
            "permissionDecisionReason": result.get("reason", "blocked by ai-harness guard"),
        }
    }


def hook_mode() -> str:
    raw = os.environ.get("AI_HARNESS_HOOK_MODE", "enforce").strip().lower()
    if raw in ("audit", "enforce"):
        return raw
    print(f"[warn] invalid AI_HARNESS_HOOK_MODE={raw!r}; using 'enforce'", file=sys.stderr)
    return "enforce"


def _is_banned_model(val: str) -> bool:
    low = val.strip().lower()
    return BANNED_GEMINI_MODEL_SUBSTR in low or low in BANNED_GEMINI_MODEL_EXACT


def _read_hook_stdin_checked() -> tuple[dict[str, Any], str | None]:
    if sys.stdin.isatty():
        return {}, None
    try:
        raw = sys.stdin.read(HOOK_STDIN_MAX + 1)
    except OSError:
        return {}, "unreadable hook stdin"
    if not raw or not raw.strip():
        return {}, None
    if len(raw) > HOOK_STDIN_MAX:
        return {}, f"hook stdin exceeds {HOOK_STDIN_MAX} bytes (truncated)"
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError:
        return {}, "malformed hook stdin JSON"
    if not isinstance(parsed, dict):
        return {}, "hook stdin JSON root is not an object"
    return parsed, None


def _read_hook_stdin() -> dict[str, Any]:
    return _read_hook_stdin_checked()[0]


def _iter_arg_leaves(obj: Any, parent_key: str = "") -> list[tuple[str, str]]:
    leaves: list[tuple[str, str]] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            k_str = str(k)
            leaves.extend(_iter_arg_leaves(v, k_str))
    elif isinstance(obj, list):
        for item in obj:
            leaves.extend(_iter_arg_leaves(item, parent_key))
    elif isinstance(obj, str):
        leaves.append((parent_key, obj))
    return leaves


def _tokenize_command(cmd_str: str) -> list[str]:
    try:
        return shlex.split(cmd_str)
    except ValueError:
        return cmd_str.split()


def evaluate_pre_tool_use(event: dict[str, Any], cwd: Path | None = None) -> dict[str, Any]:
    model_name = event.get("modelName")
    if isinstance(model_name, str) and _is_banned_model(model_name):
        return {"decision": "deny", "reason": f"banned model '{BANNED_GEMINI_MODEL_SUBSTR}' blocked"}

    tool_call = event.get("toolCall") if isinstance(event.get("toolCall"), dict) else {}
    tool_name = str(tool_call.get("name") or event.get("tool_name") or "")
    is_write = _is_write_tool(tool_name)
    args = tool_call.get("args") if isinstance(tool_call.get("args"), dict) else {}
    if not args and isinstance(event.get("args"), dict):
        args = event["args"]

    ro_policy = load_read_only_policy(cwd=cwd)
    override_applied: str | None = None

    force_ask_reason: str | None = None
    if ro_policy["enabled"] and is_write:
        if "write_tools" in ro_policy["scopes"] or tool_name.lower() in ro_policy["allow_write_tools"]:
            override_applied = f"write_tool:{tool_name} ({ro_policy['reason'] or 'override'})"
            force_ask_reason = f"read-only override requires confirmation for {tool_name}"
        else:
            return {"decision": "deny", "reason": f"read-only mode: write tool '{tool_name}' blocked"}

    for key, val in _iter_arg_leaves(args):
        kl = key.lower()
        if "model" in kl and _is_banned_model(val):
            return {"decision": "deny", "reason": f"banned model override '{BANNED_GEMINI_MODEL_SUBSTR}' blocked"}

        if kl in PATH_ARG_KEYS or kl.endswith("_path") or kl.endswith("path") or kl.endswith("file"):
            stripped = val.strip()
            if stripped:
                p = Path(stripped)
                if _is_secret_path(p):
                    return {"decision": "deny", "reason": f"secret path access blocked: {stripped}"}
                if is_write and force_ask_reason is None and _is_protected_harness_path(p):
                    force_ask_reason = f"explicit confirmation required for protected harness path: {stripped}"

        if kl in COMMAND_ARG_KEYS:
            if BANNED_GEMINI_MODEL_SUBSTR in val.lower():
                return {"decision": "deny", "reason": f"banned model override '{BANNED_GEMINI_MODEL_SUBSTR}' blocked"}
            m_secret = SECRET_TEXT_RE.search(val)
            if m_secret:
                return {"decision": "deny", "reason": f"secret path access blocked: {m_secret.group(0)}"}
            has_shell_mutation = bool(SHELL_MUTATION_RE.search(val))
            if ro_policy["enabled"]:
                if SQL_WRITE_RE.search(val) or has_shell_mutation:
                    return {"decision": "deny", "reason": "read-only mode: mutating command blocked"}
                if HTTP_WRITE_RE.search(val):
                    hosts = {h.lower() for h in URL_HOST_RE.findall(val)}
                    allowed_hosts = set(ro_policy["allow_http_post_hosts"])
                    if "http_post_read" in ro_policy["scopes"] and (not allowed_hosts or hosts.issubset(allowed_hosts) and bool(hosts)):
                        override_applied = f"http_post_read ({ro_policy['reason'] or 'override'})"
                        if force_ask_reason is None:
                            force_ask_reason = "read-only override requires confirmation for HTTP write method"
                    else:
                        return {"decision": "deny", "reason": "read-only mode: HTTP write method blocked"}
            for tok in [t for part in _tokenize_command(val) for t in SHELL_SPLIT_RE.split(part)]:
                cleaned = tok
                if not cleaned:
                    continue
                candidates = [cleaned]
                if "=" in cleaned:
                    candidates.append(cleaned.split("=", 1)[1].strip("'\""))
                for cand in candidates:
                    if not cand:
                        continue
                    p = Path(cand)
                    if _is_secret_path(p):
                        return {"decision": "deny", "reason": f"secret path access blocked: {cand}"}
                    if has_shell_mutation and force_ask_reason is None and _is_protected_harness_path(p):
                        force_ask_reason = f"explicit confirmation required for protected harness path: {cand}"
            if force_ask_reason is None:
                for label, pat in DESTRUCTIVE_PATTERNS:
                    if pat.search(val):
                        force_ask_reason = f"explicit confirmation required for {label}"
                        break

    if force_ask_reason is not None:
        out: dict[str, Any] = {"decision": "force_ask", "reason": force_ask_reason}
        if override_applied:
            out["override_applied"] = override_applied
        return out
    return {"decision": "allow"}


def cmd_hook_guard(home: Path, host: str = "antigravity") -> int:
    if os.environ.get("AI_HARNESS_NO_HOOKS") == "1":
        try:
            append_trace(
                home,
                {"host": host},
                event_kind="HookBypassAudit",
                extra={"env": "AI_HARNESS_NO_HOOKS=1", "host": host},
            )
        except OSError:
            pass
        print(json.dumps(format_guard_response({"decision": "allow"}, host=host)))
        return 0
    raw_event, stdin_err = _read_hook_stdin_checked()
    event = normalize_hook_event(raw_event, host=host)
    mode = hook_mode()
    if stdin_err:
        append_trace(
            home,
            {"host": host},
            event_kind="PreToolUseInvalidInput",
            extra={"reason": stdin_err, "mode": mode, "host": host},
        )
        result = {"decision": "force_ask", "reason": f"fail-closed: {stdin_err}"}
    else:
        result = evaluate_pre_tool_use(event)
    if result.get("override_applied"):
        append_trace(
            home,
            event,
            event_kind="ReadOnlyOverrideAudit",
            extra={"override": result["override_applied"], "host": host},
        )
    if mode != "enforce" and result.get("decision") != "allow":
        append_trace(
            home,
            event,
            event_kind="PreToolUseAudit",
            extra={
                "would_decide": result.get("decision"),
                "reason": _redact_secrets(result.get("reason", "")),
                "host": host,
            },
        )
        print(json.dumps(format_guard_response({"decision": "allow"}, host=host)))
        return 0
    if mode == "enforce" and result.get("decision") != "allow" and not stdin_err:
        append_trace(
            home,
            event,
            event_kind="PreToolUseEnforce",
            extra={
                "decision": result.get("decision"),
                "reason": _redact_secrets(result.get("reason", "")),
                "host": host,
            },
        )
    print(json.dumps(format_guard_response(result, host=host), ensure_ascii=False))
    return 0


RUN_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


def run_state_path(repo_dir: Path, run_id: str) -> Path:
    return repo_dir / ".work" / "handoffs" / run_id / ".state.json"


def check_run_budget_state(
    state_path: Path,
    budget: dict[str, Any] | None = None,
    max_strikes: int = 2,
    now_ts: float | None = None,
) -> tuple[bool, str | None, dict[str, Any]]:
    state = load_json_file(state_path) if state_path.is_file() else {}
    strikes = state.get("consecutive_failures", state.get("strikes", 0))
    if isinstance(strikes, int) and not isinstance(strikes, bool) and strikes >= max_strikes:
        return False, "two_strike_halt", state

    eff_budget = budget if isinstance(budget, dict) else (state.get("budget") if isinstance(state.get("budget"), dict) else {})
    if eff_budget:
        iters = state.get("iterations", state.get("invocation_num", 0))
        max_iters = eff_budget.get("max_iterations")
        if isinstance(max_iters, int) and not isinstance(max_iters, bool) and isinstance(iters, int) and iters > max_iters:
            return False, "max_iterations", state

        max_dur = eff_budget.get("max_duration_s")
        if isinstance(max_dur, (int, float)) and not isinstance(max_dur, bool):
            elapsed = state.get("elapsed_s")
            if elapsed is None and isinstance(state.get("started_at"), (int, float)):
                elapsed = (now_ts if now_ts is not None else time.time()) - float(state["started_at"])
            if isinstance(elapsed, (int, float)) and elapsed > max_dur:
                return False, "max_duration", state

        max_tok = eff_budget.get("max_tokens")
        tok_used = state.get("tokens_used", 0)
        if isinstance(max_tok, int) and not isinstance(max_tok, bool) and isinstance(tok_used, int) and tok_used > max_tok:
            return False, "max_tokens", state

        max_cost = eff_budget.get("max_cost_usd")
        cost_used = state.get("cost_usd", 0.0)
        if isinstance(max_cost, (int, float)) and not isinstance(max_cost, bool) and isinstance(cost_used, (int, float)) and cost_used > max_cost:
            return False, "max_cost", state

    return True, None, state


def update_run_budget_state(
    state_path: Path, updates: dict[str, Any], *, inc_strikes: int = 0, inc_iterations: int = 0,
) -> dict[str, Any]:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    with state_path.with_suffix(".lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = load_json_file(state_path) if state_path.is_file() else {}
        state.update(updates)
        for key, legacy, delta in (
            ("consecutive_failures", "strikes", inc_strikes),
            ("iterations", "invocation_num", inc_iterations),
        ):
            if delta:
                current = state.get(key, state.get(legacy, 0))
                state[key] = (current if _is_non_neg_int(current) else 0) + delta
        state["updated_at"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
        atomic_write_json(state_path, state)
        return state


def _env_int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, str(default)))
    except ValueError:
        return default


def evaluate_budget_event(
    event: dict[str, Any],
    home: Path,
    event_kind: str | None = None,
    max_iterations: int | None = None,
) -> dict[str, Any]:
    resolved_kind = event_kind
    if not resolved_kind:
        if "invocationNum" in event:
            resolved_kind = "PreInvocation"
        elif "terminationReason" in event or "executionNum" in event:
            resolved_kind = "Stop"
        else:
            resolved_kind = "PreInvocation"

    if resolved_kind == "Stop":
        sdir = ensure_state_dir(home)
        state_file = sdir / "budget-state.json"
        conv_id = str(event.get("conversationId") or "default")
        with open(sdir / ".budget-state.lock", "w", encoding="utf-8") as lf:
            fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
            try:
                all_state = load_json_file(state_file) if state_file.is_file() else {}
                prev = all_state.pop(conv_id, None)
                prev_dict = prev if isinstance(prev, dict) else {}
                entry = {
                    "executionNum": event.get("executionNum"),
                    "pre_invocations": prev_dict.get("pre_invocations", 0),
                    "max_invocation_num": prev_dict.get("max_invocation_num"),
                    "warned": prev_dict.get("warned", False),
                    "terminationReason": event.get("terminationReason"),
                    "error": _redact_secrets(event.get("error")) if event.get("error") else None,
                    "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
                }
                all_state[conv_id] = entry
                while len(all_state) > BUDGET_STATE_MAX_ENTRIES:
                    all_state.pop(next(iter(all_state)))
                atomic_write_json(state_file, all_state, mode=0o600)
            finally:
                fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
        return {}

    sdir = ensure_state_dir(home)
    state_file = sdir / "budget-state.json"
    conv_id = str(event.get("conversationId") or "default")
    inv_num = event.get("invocationNum")
    inv_int = inv_num if isinstance(inv_num, int) and not isinstance(inv_num, bool) else None
    limit = max_iterations
    if limit is None:
        limit = max(1, _env_int("AI_HARNESS_MAX_ITERATIONS", DEFAULT_MAX_ITERATIONS))
    warn_before = max(0, min(_env_int("AI_HARNESS_WARN_BEFORE", 5), limit - 1))
    warn = False
    with open(sdir / ".budget-state.lock", "w", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            all_state = load_json_file(state_file) if state_file.is_file() else {}
            prev = all_state.pop(conv_id, None)
            entry = dict(prev) if isinstance(prev, dict) else {}
            cur_pre = entry.get("pre_invocations", 0)
            entry["pre_invocations"] = (cur_pre if isinstance(cur_pre, int) and not isinstance(cur_pre, bool) else 0) + 1
            if inv_int is not None:
                prev_max = entry.get("max_invocation_num")
                entry["max_invocation_num"] = max(prev_max, inv_int) if isinstance(prev_max, int) else inv_int
                if inv_int <= limit - warn_before:
                    entry["warned"] = False
                elif inv_int <= limit and entry.get("warned") is not True:
                    entry["warned"] = warn = True
            entry["ts"] = datetime.datetime.now().astimezone().isoformat(timespec="seconds")
            all_state[conv_id] = entry
            while len(all_state) > BUDGET_STATE_MAX_ENTRIES:
                all_state.pop(next(iter(all_state)))
            atomic_write_json(state_file, all_state, mode=0o600)
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)

    if warn:
        append_trace(home, event, event_kind="PreInvocationWarn", extra={"limit": limit, "invocationNum": inv_int})
        print(f"ai-harness budget warning: invocation {inv_int}/{limit}. Finish or checkpoint now.", file=sys.stderr)

    if inv_int is not None and inv_int > limit:
        msg = (
            f"ai-harness budget exceeded: invocationNum ({inv_int}) > "
            f"max_iterations ({limit}) [stop_reason=max_iterations]"
        )
        return {
            "terminationBehavior": "terminate",
            "injectSteps": [{"errorMessage": {"userMessage": msg}}],
        }
    return {}


def cmd_hook_budget(home: Path, event_kind: str | None = None, max_iterations: int | None = None) -> int:
    if os.environ.get("AI_HARNESS_NO_HOOKS") == "1":
        print("{}")
        return 0
    event = normalize_hook_event(_read_hook_stdin(), host="antigravity")
    result = evaluate_budget_event(event, home, event_kind=event_kind, max_iterations=max_iterations)
    if result.get("terminationBehavior") == "terminate":
        reason = (
            result.get("injectSteps", [{}])[0]
            .get("errorMessage", {})
            .get("userMessage", "max_iterations")
        )
        if hook_mode() != "enforce":
            append_trace(
                home,
                event,
                event_kind="PreInvocationAudit",
                extra={"would_terminate": True, "reason": reason},
            )
            print(f"[audit] hook-budget would terminate: {result}", file=sys.stderr)
            print("{}")
            return 0
        append_trace(
            home,
            event,
            event_kind="PreInvocationEnforce",
            extra={"terminated": True, "reason": reason},
        )
    print(json.dumps(result, ensure_ascii=False))
    return 0


def _redact_secrets(obj: Any) -> Any:
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        for k, v in obj.items():
            k_str = str(k)
            if any(sub in k_str.lower() for sub in SECRET_KEY_SUBSTRS):
                out[k_str] = "[REDACTED]"
            else:
                out[k_str] = _redact_secrets(v)
        return out
    if isinstance(obj, list):
        return [_redact_secrets(item) for item in obj]
    if isinstance(obj, str):
        redacted = obj
        for pat, repl in SECRET_VALUE_PATTERNS:
            redacted = pat.sub(repl, redacted)
        return redacted
    return obj


def _truncate_args(obj: Any, parent_key: str = "") -> tuple[Any, bool]:
    if isinstance(obj, dict):
        out: dict[str, Any] = {}
        truncated = False
        for k, v in obj.items():
            k_str = str(k)
            val, was_trunc = _truncate_args(v, k_str)
            out[k_str] = val
            truncated = truncated or was_trunc
        return out, truncated
    if isinstance(obj, list):
        out_list: list[Any] = []
        truncated = False
        for item in obj:
            val, was_trunc = _truncate_args(item, parent_key)
            out_list.append(val)
            truncated = truncated or was_trunc
        return out_list, truncated
    if isinstance(obj, str):
        kl = parent_key.lower()
        limit = (
            TRACE_KEY_ARG_MAX_CHARS
            if (kl in PATH_ARG_KEYS or kl in COMMAND_ARG_KEYS or kl.endswith("path"))
            else TRACE_ARG_MAX_CHARS
        )
        if len(obj) > limit:
            omitted = len(obj) - limit
            return f"{obj[:limit]}...[truncated {omitted} chars]", True
        return obj, False
    return obj, False


def _classify_error(err: Any) -> str:
    text = str(err).lower()
    if "429" in text or "resourceexhausted" in text or "quota" in text:
        return "provider_quota"
    if (
        "503" in text
        or "unavailable" in text
        or "no capacity" in text
        or "transport error" in text
        or "request failed" in text
    ):
        return "provider_unavailable"
    if (
        "aside isn't running" in text
        or "extension request timeout" in text
        or "path escapes" in text
        or "timed out" in text
        or "permissionerror" in text
        or "eperm" in text
    ):
        return "tool_env"
    return "agent_error"


def _rotate_traces_if_needed(
    tfile: Path,
    max_bytes: int = TRACES_MAX_BYTES,
    max_rotations: int = TRACES_MAX_ROTATIONS,
) -> None:
    if not tfile.is_file():
        return
    try:
        if tfile.stat().st_size < max_bytes:
            return
    except OSError:
        return
    for idx in range(max_rotations, 0, -1):
        src = tfile if idx == 1 else tfile.with_name(f"{tfile.name}.{idx - 1}")
        dst = tfile.with_name(f"{tfile.name}.{idx}")
        if src.is_file():
            os.replace(src, dst)


def append_trace(
    home: Path,
    event: dict[str, Any],
    event_kind: str | None = None,
    extra: dict[str, Any] | None = None,
    max_bytes: int = TRACES_MAX_BYTES,
) -> Path:
    sdir = ensure_state_dir(home)
    tfile = sdir / "traces.jsonl"

    tool_call = event.get("toolCall") if isinstance(event.get("toolCall"), dict) else None
    resolved_kind = event_kind or ("PostToolUse" if tool_call is not None else "Stop")

    record: dict[str, Any] = {
        "ts": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "event": resolved_kind,
    }
    if event.get("conversationId") is not None:
        record["conversationId"] = str(event["conversationId"])
    if event.get("host") is not None:
        record["host"] = str(event["host"])
    if event.get("transcript_path"):
        record["transcript_path"] = str(event["transcript_path"])
    if tool_call is not None:
        if tool_call.get("id") is not None:
            record["tool_call_id"] = str(tool_call["id"])
        if tool_call.get("name") is not None:
            record["tool_name"] = str(tool_call["name"])
        if "args" in tool_call:
            redacted_args = _redact_secrets(tool_call["args"])
            trunc_args, was_truncated = _truncate_args(redacted_args)
            record["args"] = trunc_args
            if was_truncated:
                record["args_truncated"] = True
    if event.get("error"):
        record["error"] = _redact_secrets(event["error"])
        record["error_class"] = _classify_error(event["error"])
    if event.get("terminationReason") is not None:
        record["terminationReason"] = str(event["terminationReason"])
    if event.get("executionNum") is not None:
        record["executionNum"] = event["executionNum"]
    if event.get("latency_ms") is not None:
        record["latency_ms"] = event["latency_ms"]
    if extra:
        for k, v in extra.items():
            if v is not None:
                record[k] = _redact_secrets(v)

    line = json.dumps(record, ensure_ascii=False) + "\n"
    lock_path = sdir / ".traces.lock"
    with open(lock_path, "w", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            _rotate_traces_if_needed(tfile, max_bytes=max_bytes)
            with open(tfile, "a", encoding="utf-8") as tf:
                tf.write(line)
                tf.flush()
                os.fsync(tf.fileno())
            os.chmod(tfile, 0o600)
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
    return tfile


def cmd_hook_telemetry(home: Path, event_kind: str | None = None, host: str = "antigravity") -> int:
    if os.environ.get("AI_HARNESS_NO_HOOKS") == "1" or not _telemetry_enabled():
        print("{}")
        return 0
    raw_event = _read_hook_stdin()
    if host == "claude" and raw_event.get("stop_hook_active"):
        print("{}")
        return 0
    if raw_event:
        event = normalize_hook_event(raw_event, host=host)
        append_trace(home, event, event_kind=event_kind)
    print("{}")
    return 0


def _resolve_contained_path(raw_path: str, allowed_roots: list[Path]) -> tuple[Path | None, str | None]:
    p = Path(raw_path)
    if ".." in p.parts:
        return None, f"path traversal '..' not allowed: {raw_path}"
    if _is_secret_path(p):
        return None, f"secret path rejected: {raw_path}"

    candidates = [p] if p.is_absolute() else [root / p for root in allowed_roots]
    for cand in candidates:
        if cand.is_symlink():
            resolved = cand.resolve()
            if not any(resolved.is_relative_to(r) for r in allowed_roots):
                return None, f"symlink escapes allowed root: {raw_path}"
            if _is_secret_path(resolved):
                return None, f"secret path rejected: {raw_path}"
            return resolved, None
        resolved = cand.resolve()
        if any(resolved.is_relative_to(r) for r in allowed_roots):
            if _is_secret_path(resolved):
                return None, f"secret path rejected: {raw_path}"
            if resolved.exists():
                return resolved, None

    if not p.is_absolute() and allowed_roots:
        resolved_first = (allowed_roots[0] / p).resolve()
        if not any(resolved_first.is_relative_to(r) for r in allowed_roots):
            return None, f"path escapes allowed root: {raw_path}"
        return resolved_first, None
    return None, f"path escapes allowed root: {raw_path}"


def freeze_prefix(
    inputs: list[str],
    output: Path,
    root: Path | None = None,
    max_bytes: int = DEFAULT_FREEZE_MAX_BYTES,
    sort_inputs: bool = False,
) -> dict[str, Any]:
    if not inputs:
        raise ValueError("at least one --input path is required")
    base_root = (root or Path.cwd()).resolve()

    resolved_out = (output if output.is_absolute() else base_root / output).resolve()
    if output.is_symlink() or not resolved_out.is_relative_to(base_root):
        raise ValueError(f"output path escapes root {base_root}: {output}")
    if _is_secret_path(resolved_out):
        raise ValueError(f"refusing to write secret-named output: {output}")

    resolved_items: list[tuple[str, Path]] = []
    for raw in inputs:
        raw_p = Path(raw)
        if ".." in raw_p.parts:
            raise ValueError(f"path traversal '..' not allowed: {raw}")
        cand = raw_p if raw_p.is_absolute() else base_root / raw_p
        if cand.is_symlink():
            target = cand.resolve()
            if not target.is_relative_to(base_root):
                raise ValueError(f"input symlink escapes root {base_root}: {raw}")
            cand_resolved = target
        else:
            cand_resolved = cand.resolve()
        if not cand_resolved.is_relative_to(base_root):
            raise ValueError(f"input path escapes root {base_root}: {raw}")
        if _is_secret_path(raw_p) or _is_secret_path(cand_resolved):
            raise ValueError(f"secret input path rejected: {raw}")
        if not cand_resolved.is_file():
            raise FileNotFoundError(f"input file not found: {raw}")
        rel_posix = cand_resolved.relative_to(base_root).as_posix()
        resolved_items.append((rel_posix, cand_resolved))

    if sort_inputs:
        resolved_items.sort(key=lambda item: item[0])

    parts: list[str] = ["<documents>"]
    warnings: list[str] = []
    for rel_posix, fpath in resolved_items:
        raw_bytes = fpath.read_bytes()
        try:
            text = raw_bytes.decode("utf-8")
        except UnicodeDecodeError as exc:
            raise ValueError(f"non-UTF-8/binary input rejected ({rel_posix}): {exc}") from exc
        normalized = text.replace("\r\n", "\n").replace("\r", "\n")
        for pat in VOLATILE_PATTERNS:
            if pat.search(normalized):
                warnings.append(f"volatile pattern ({pat.pattern}) detected in {rel_posix}")
        safe_body = normalized.replace("</document>", "&lt;/document&gt;")
        parts.append(f"<document path={quoteattr(rel_posix)}>\n{safe_body}\n</document>")
    parts.append("</documents>\n")

    rendered = "\n".join(parts)
    rendered_bytes = rendered.encode("utf-8")
    if len(rendered_bytes) > max_bytes:
        raise ValueError(f"frozen prefix ({len(rendered_bytes)} bytes) exceeds max_bytes ({max_bytes})")

    atomic_write_text(resolved_out, rendered)
    approx_tokens = max(1, len(rendered_bytes) // 4) if rendered_bytes else 0
    return {
        "path": resolved_out.relative_to(base_root).as_posix(),
        "sha256": sha256_bytes(rendered_bytes),
        "bytes": len(rendered_bytes),
        "approx_tokens": approx_tokens,
        "warnings": warnings,
    }

PACKET_SPECS: dict[str, dict[str, Any]] = {
    "TaskRequest": {
        "required": {
            "schema_version": str,
            "task_id": str,
            "role": str,
            "base_sha": str,
            "consent_ref": str,
            "objective": str,
            "write_scope": list,
            "verification_commands": list,
        },
        "enums": {"role": {"implementer", "reviewer", "scout"}},
    },
    "ReturnPacket": {
        "required": {
            "schema_version": str,
            "task_id": str,
            "role": str,
            "model_used": str,
            "status": str,
            "target_revision": str,
            "summary": str,
            "changed_files": list,
            "evidence": list,
        },
        "enums": {"status": {"complete", "incomplete", "blocked"}},
    },
    "ReviewVerdict": {
        "required": {
            "schema_version": str,
            "task_id": str,
            "target_revision": str,
            "reviewer_model": str,
            "verdict": str,
            "critical_findings": list,
            "non_blocking_notes": list,
            "checks_run": list,
        },
        "enums": {"verdict": {"PASS", "FAIL", "INCONCLUSIVE", "BLOCKED"}},
    },
    "EscalationPacket": {
        "required": {
            "schema_version": str,
            "task_id": str,
            "failure_type": str,
            "decision_needed": str,
            "attempts_made": int,
            "uncommitted_state": str,
            "root_cause_hypothesis": str,
            "error_trace_excerpt": str,
        },
        "enums": {
            "failure_type": {
                "logic_fail",
                "scope_violation",
                "interface_mismatch",
                "consent_required",
                "env_blocked",
            },
            "uncommitted_state": {"preserved", "stashed", "reverted"},
        },
    },
    "OperationClosurePacket": {
        "required": {
            "schema_version": str,
            "task_id": str,
            "op_slice_id": str,
            "stage_refs": list,
            "observation_window_complete": bool,
            "slo_met": bool,
            "cost_within_ceiling": bool,
            "incident_ids": list,
            "status": str,
        },
        "enums": {"status": {"PASS", "FAIL", "PENDING_OBSERVATION"}},
    },
}

PACKET_KEY_TIERS: dict[str, int] = {
    # Tier 1: Identity
    "schema_version": 1,
    "task_id": 1,
    "run_id": 1,
    "op_slice_id": 1,
    # Tier 2: Decision / Status
    "role": 2,
    "risk_tier": 2,
    "slice_id": 2,
    "stage_refs": 2,
    "model_used": 2,
    "session_id": 2,
    "reviewer_model": 2,
    "reviewer_session_id": 2,
    "independent_verifier": 2,
    "base_sha": 2,
    "consent_ref": 2,
    "status": 2,
    "verdict": 2,
    "failure_type": 2,
    "stop_reason": 2,
    "decision_needed": 2,
    "objective": 2,
    "target_revision": 2,
    "summary": 2,
    # Tier 3: Details / Evidence
    "acceptance_criteria": 3,
    "rollback_note": 3,
    "write_scope": 3,
    "inputs": 3,
    "constraints": 3,
    "required_reading": 3,
    "verification_commands": 3,
    "budget": 3,
    "changed_files": 3,
    "evidence": 3,
    "alignment_slices": 3,
    "critical_findings": 3,
    "non_blocking_notes": 3,
    "checks_run": 3,
    "attempts_made": 3,
    "uncommitted_state": 3,
    "root_cause_hypothesis": 3,
    "error_trace_excerpt": 3,
    "assumptions": 3,
    "limitations": 3,
    "open_questions": 3,
    "observation_window_complete": 3,
    "slo_met": 3,
    "cost_within_ceiling": 3,
    "incident_ids": 3,
    "postmortem_closed": 3,
    # Tier 4: Data Plane Pointers & Telemetry
    "artifacts": 4,
    "shared_prefix_ref": 4,
    "cache_cohort": 4,
    "cache_key": 4,
    "cache_metrics": 4,
}


def _infer_packet_type(data: dict[str, Any]) -> str | None:
    if "op_slice_id" in data:
        return "OperationClosurePacket"
    if "verdict" in data:
        return "ReviewVerdict"
    if "failure_type" in data:
        return "EscalationPacket"
    if "status" in data and "changed_files" in data:
        return "ReturnPacket"
    if "write_scope" in data and "objective" in data:
        return "TaskRequest"
    return None


def _is_non_neg_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool) and val >= 0


def _verify_file_reference(
    label: str,
    ref: Any,
    allowed_roots: list[Path],
    errors: list[str],
) -> None:
    if not isinstance(ref, dict):
        errors.append(f"{label} must be an object")
        return
    ref_path_str = ref.get("path")
    ref_sha = ref.get("sha256")
    if not isinstance(ref_path_str, str) or not ref_path_str.strip():
        errors.append(f"{label}.path must be a non-empty string")
    if not isinstance(ref_sha, str) or not SHA256_RE.match(ref_sha):
        errors.append(f"{label}.sha256 must be a 64-char lowercase hex string")
    if isinstance(ref_path_str, str) and ref_path_str.strip() and isinstance(ref_sha, str) and SHA256_RE.match(ref_sha):
        resolved_ref, path_err = _resolve_contained_path(ref_path_str, allowed_roots)
        if path_err:
            errors.append(f"{label} {path_err}")
        elif resolved_ref is None or not resolved_ref.is_file():
            errors.append(f"{label} file not found: {ref_path_str}")
        else:
            actual_sha = sha256_file(resolved_ref)
            if actual_sha != ref_sha:
                errors.append(
                    f"{label} sha256 mismatch for {ref_path_str}: "
                    f"expected {ref_sha}, got {actual_sha}"
                )


def validate_packet(
    packet_path: Path,
    packet_type: str | None = None,
    base_dir: Path | None = None,
    state_file: Path | None = None,
    implementer_packet: Path | None = None,
) -> tuple[bool, list[str], dict[str, Any]]:
    errors: list[str] = []
    if not packet_path.is_file():
        return False, [f"packet file not found: {packet_path}"], {}

    raw_bytes = packet_path.read_bytes()
    if len(raw_bytes) > PACKET_MAX_BYTES:
        errors.append(f"packet exceeds {PACKET_MAX_BYTES} bytes ({len(raw_bytes)} bytes)")

    try:
        data = json.loads(raw_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        return False, errors + [f"invalid UTF-8 JSON: {exc}"], {}

    if not isinstance(data, dict):
        return False, errors + ["packet root must be a JSON object"], {}

    resolved_type = packet_type or _infer_packet_type(data)
    if not resolved_type or resolved_type not in PACKET_SPECS:
        return False, errors + [f"unknown or uninferrable packet type: {resolved_type}"], data

    if data.get("schema_version") != "1.0":
        errors.append(f"schema_version must be '1.0', got {data.get('schema_version')!r}")

    spec = PACKET_SPECS[resolved_type]
    for field, expected_type in spec["required"].items():
        if field not in data:
            errors.append(f"[{resolved_type}] missing required field: {field}")
            continue
        val = data[field]
        if expected_type is int and isinstance(val, bool):
            errors.append(f"[{resolved_type}] {field} must be int, got bool")
        elif not isinstance(val, expected_type):
            errors.append(f"[{resolved_type}] {field} must be {expected_type.__name__}")
        elif expected_type is str and not val.strip():
            errors.append(f"[{resolved_type}] {field} must be non-empty")

    for field, allowed in spec["enums"].items():
        if field in data and isinstance(data[field], str) and data[field] not in allowed:
            errors.append(f"[{resolved_type}] invalid {field}={data[field]!r}; allowed={sorted(allowed)}")

    max_tier = 0
    max_tier_key = ""
    for key in data.keys():
        tier = PACKET_KEY_TIERS.get(key)
        if tier is None:
            continue
        if tier < max_tier:
            errors.append(
                f"[{resolved_type}] key order violation: '{key}' (tier {tier}) "
                f"must appear before '{max_tier_key}' (tier {max_tier})"
            )
        elif tier > max_tier:
            max_tier = tier
            max_tier_key = key

    if resolved_type == "EscalationPacket" and isinstance(data.get("attempts_made"), int) and not isinstance(data.get("attempts_made"), bool):
        if data["attempts_made"] < 1:
            errors.append("[EscalationPacket] attempts_made must be >= 1")

    allowed_roots = [base_dir.resolve()] if base_dir is not None else [
        packet_path.parent.resolve(),
        Path.cwd().resolve(),
    ]

    if resolved_type == "ReturnPacket" and "artifacts" in data and data["artifacts"] is not None:
        if not isinstance(data["artifacts"], list):
            errors.append("[ReturnPacket] artifacts must be a list")
        else:
            for idx, art in enumerate(data["artifacts"]):
                _verify_file_reference(f"[ReturnPacket] artifacts[{idx}]", art, allowed_roots, errors)

    if resolved_type == "TaskRequest":
        if "risk_tier" in data and data["risk_tier"] is not None:
            if data["risk_tier"] not in {"T1", "T2", "T3"}:
                errors.append(f"[TaskRequest] invalid risk_tier={data['risk_tier']!r}; allowed=['T1', 'T2', 'T3']")
        if "acceptance_criteria" in data and data["acceptance_criteria"] is not None:
            ac = data["acceptance_criteria"]
            if not isinstance(ac, list) or not all(isinstance(x, str) and x.strip() for x in ac):
                errors.append("[TaskRequest] acceptance_criteria must be a list of non-empty strings")
        if "budget" in data and data["budget"] is not None:
            budget = data["budget"]
            if not isinstance(budget, dict):
                errors.append("[TaskRequest] budget must be an object")
            else:
                for bfield in BUDGET_INT_FIELDS:
                    if bfield in budget and budget[bfield] is not None:
                        bval = budget[bfield]
                        if not isinstance(bval, int) or isinstance(bval, bool) or bval <= 0:
                            errors.append(f"[TaskRequest] budget.{bfield} must be a positive int")
                for bfield in BUDGET_FLOAT_FIELDS:
                    if bfield in budget and budget[bfield] is not None:
                        bval = budget[bfield]
                        if not isinstance(bval, (int, float)) or isinstance(bval, bool) or bval <= 0:
                            errors.append(f"[TaskRequest] budget.{bfield} must be a positive number")
        if "cache_cohort" in data and data["cache_cohort"] is not None:
            if not isinstance(data["cache_cohort"], str) or data["cache_cohort"] not in CACHE_COHORTS:
                errors.append(
                    f"[TaskRequest] invalid cache_cohort={data['cache_cohort']!r}; allowed={sorted(CACHE_COHORTS)}"
                )
        if "cache_key" in data and data["cache_key"] is not None:
            if not isinstance(data["cache_key"], str) or not data["cache_key"].strip():
                errors.append("[TaskRequest] cache_key must be a non-empty string")
        if "shared_prefix_ref" in data and data["shared_prefix_ref"] is not None:
            _verify_file_reference("[TaskRequest] shared_prefix_ref", data["shared_prefix_ref"], allowed_roots, errors)

    if resolved_type in ("ReturnPacket", "EscalationPacket"):
        if "stop_reason" in data and data["stop_reason"] is not None:
            if not isinstance(data["stop_reason"], str) or data["stop_reason"] not in STOP_REASONS:
                errors.append(
                    f"[{resolved_type}] invalid stop_reason={data['stop_reason']!r}; allowed={sorted(STOP_REASONS)}"
                )

    if resolved_type in ("ReturnPacket", "ReviewVerdict"):
        if "cache_cohort" in data and data["cache_cohort"] is not None:
            if not isinstance(data["cache_cohort"], str) or data["cache_cohort"] not in CACHE_COHORTS:
                errors.append(
                    f"[{resolved_type}] invalid cache_cohort={data['cache_cohort']!r}; allowed={sorted(CACHE_COHORTS)}"
                )
        if "cache_metrics" in data and data["cache_metrics"] is not None:
            cm = data["cache_metrics"]
            if not isinstance(cm, dict):
                errors.append(f"[{resolved_type}] cache_metrics must be an object")
            else:
                in_tok = cm.get("input_tokens")
                read_tok = cm.get("cached_read_tokens", 0)
                write_tok = cm.get("cache_write_tokens", 0)
                if not _is_non_neg_int(in_tok):
                    errors.append(f"[{resolved_type}] cache_metrics.input_tokens must be a non-negative int")
                if not _is_non_neg_int(read_tok):
                    errors.append(f"[{resolved_type}] cache_metrics.cached_read_tokens must be a non-negative int")
                if not _is_non_neg_int(write_tok):
                    errors.append(f"[{resolved_type}] cache_metrics.cache_write_tokens must be a non-negative int")
                if _is_non_neg_int(in_tok) and _is_non_neg_int(read_tok) and _is_non_neg_int(write_tok):
                    if read_tok + write_tok > in_tok:
                        errors.append(
                            f"[{resolved_type}] cache_metrics cached_read_tokens ({read_tok}) + "
                            f"cache_write_tokens ({write_tok}) exceeds input_tokens ({in_tok})"
                        )

    if resolved_type in ("TaskRequest", "ReturnPacket", "ReviewVerdict"):
        slice_id = data.get("slice_id")
        if slice_id is not None:
            if not isinstance(slice_id, str) or not re.fullmatch(r"[0-9]{2,}", slice_id):
                errors.append(f"[{resolved_type}] slice_id must match ^[0-9]{{2,}}$; got {slice_id!r}")
                slice_id = None
        if "stage_refs" in data and data["stage_refs"] is not None:
            refs = data["stage_refs"]
            if not isinstance(refs, list) or not refs or len(refs) != len(set(refs)):
                errors.append(f"[{resolved_type}] stage_refs must be a non-empty unique list")
            else:
                for ref in refs:
                    m = re.fullmatch(r"(REQ|PLAN|IMPL|VER|OP|SEC)-([0-9]{2,})", ref) if isinstance(ref, str) else None
                    if not m:
                        errors.append(f"[{resolved_type}] invalid stage_ref={ref!r}")
                    elif slice_id is not None and m.group(2) != slice_id:
                        errors.append(
                            f"[{resolved_type}] stage_ref {ref!r} does not match slice_id {slice_id!r}"
                        )

    if resolved_type == "ReviewVerdict":
        if "independent_verifier" in data and data["independent_verifier"] is not None:
            if not isinstance(data["independent_verifier"], bool):
                errors.append("[ReviewVerdict] independent_verifier must be a boolean")
        if "alignment_slices" in data and data["alignment_slices"] is not None:
            slices = data["alignment_slices"]
            if not isinstance(slices, list):
                errors.append("[ReviewVerdict] alignment_slices must be a list")
            else:
                seen_slices: set[str] = set()
                for idx, sl in enumerate(slices):
                    if not isinstance(sl, dict):
                        errors.append(f"[ReviewVerdict] alignment_slices[{idx}] must be an object")
                        continue
                    sid = sl.get("slice_id")
                    if not isinstance(sid, str) or not re.fullmatch(r"[0-9]{2,}", sid) or sid in seen_slices:
                        errors.append(f"[ReviewVerdict] alignment_slices[{idx}] invalid or duplicate slice_id={sid!r}")
                        continue
                    seen_slices.add(sid)
                    srefs = sl.get("stage_refs")
                    if not isinstance(srefs, list) or len(srefs) < 2 or len(srefs) != len(set(srefs)):
                        errors.append(f"[ReviewVerdict] alignment_slices[{idx}] stage_refs must contain >=2 unique refs")
                    else:
                        for ref in srefs:
                            m = re.fullmatch(r"(REQ|PLAN|IMPL|VER|OP|SEC)-([0-9]{2,})", ref) if isinstance(ref, str) else None
                            if not m:
                                errors.append(f"[ReviewVerdict] alignment_slices[{idx}] invalid stage_ref={ref!r}")
                            elif m.group(2) != sid:
                                errors.append(
                                    f"[ReviewVerdict] alignment_slices[{idx}] stage_ref {ref!r} does not match slice_id {sid!r}"
                                )
                    st = sl.get("status")
                    if st not in {"PASS", "FAIL", "INSUFFICIENT_EVIDENCE"}:
                        errors.append(f"[ReviewVerdict] alignment_slices[{idx}] invalid status={st!r}")
                    elif st != "PASS" and data.get("verdict") == "PASS":
                        errors.append(
                            f"[ReviewVerdict] alignment_slices[{idx}] (slice {sid}) is {st}; verdict cannot be PASS"
                        )
        if data.get("verdict") == "PASS" and isinstance(data.get("critical_findings"), list) and data["critical_findings"]:
            errors.append("[ReviewVerdict] critical_findings must be empty when verdict is PASS")
        if implementer_packet is not None:
            imp_ok, imp_errs, imp_data = validate_packet(implementer_packet, packet_type="ReturnPacket", base_dir=base_dir)
            if not imp_ok:
                errors.append(f"[ReviewVerdict] invalid implementer_packet: {'; '.join(imp_errs)}")
            else:
                if data.get("task_id") != imp_data.get("task_id"):
                    errors.append(
                        f"[ReviewVerdict] task_id={data.get('task_id')!r} does not match implementer task_id={imp_data.get('task_id')!r}"
                    )
                if data.get("target_revision") != imp_data.get("target_revision"):
                    errors.append(
                        f"[ReviewVerdict] target_revision={data.get('target_revision')!r} does not match implementer target_revision={imp_data.get('target_revision')!r}"
                    )
                imp_sess = imp_data.get("session_id")
                rev_sess = data.get("reviewer_session_id")
                if isinstance(imp_sess, str) and imp_sess.strip() and isinstance(rev_sess, str) and rev_sess.strip() and imp_sess == rev_sess:
                    errors.append("[ReviewVerdict] same-session self-certification blocked (reviewer_session_id == implementer session_id)")
                if data.get("verdict") == "PASS":
                    if data.get("independent_verifier") is not True:
                        errors.append("[ReviewVerdict] independent_verifier=true required for PASS when cross-checking implementer packet")
                    elif imp_data.get("model_used") == data.get("reviewer_model") and not (isinstance(rev_sess, str) and rev_sess.strip()):
                        errors.append("[ReviewVerdict] same model without distinct reviewer_session_id cannot self-certify PASS")

    if resolved_type == "OperationClosurePacket":
        op_sid = data.get("op_slice_id")
        if not isinstance(op_sid, str) or not re.fullmatch(r"[0-9]{2,}", op_sid):
            errors.append(f"[OperationClosurePacket] op_slice_id must match ^[0-9]{{2,}}$; got {op_sid!r}")
            op_sid = None
        refs = data.get("stage_refs")
        if not isinstance(refs, list) or not refs or len(refs) != len(set(refs)):
            errors.append("[OperationClosurePacket] stage_refs must be a non-empty unique list")
        else:
            for ref in refs:
                m = re.fullmatch(r"(REQ|PLAN|IMPL|VER|OP|SEC)-([0-9]{2,})", ref) if isinstance(ref, str) else None
                if not m:
                    errors.append(f"[OperationClosurePacket] invalid stage_ref={ref!r}")
                elif op_sid is not None and m.group(2) != op_sid:
                    errors.append(f"[OperationClosurePacket] stage_ref {ref!r} does not match op_slice_id {op_sid!r}")
            if op_sid is not None and f"OP-{op_sid}" not in refs:
                errors.append(f"[OperationClosurePacket] stage_refs must include 'OP-{op_sid}'")
        inc_ids = data.get("incident_ids")
        if not isinstance(inc_ids, list) or not all(isinstance(x, str) and x.strip() for x in inc_ids):
            errors.append("[OperationClosurePacket] incident_ids must be a list of non-empty strings")
        if data.get("status") == "PASS":
            if data.get("observation_window_complete") is not True:
                errors.append("[OperationClosurePacket] status cannot be PASS while observation_window_complete is false")
            if data.get("slo_met") is not True or data.get("cost_within_ceiling") is not True:
                errors.append("[OperationClosurePacket] status cannot be PASS when slo_met or cost_within_ceiling is false")
            if inc_ids and data.get("postmortem_closed") is not True:
                errors.append("[OperationClosurePacket] status cannot be PASS with unclosed postmortem")

    eff_state = state_file
    if eff_state is None and isinstance(data.get("run_id"), str) and RUN_ID_RE.match(data["run_id"]):
        cand = run_state_path(Path.cwd(), data["run_id"])
        if cand.is_file():
            eff_state = cand
    if eff_state is not None:
        st_budget = data.get("budget") if resolved_type == "TaskRequest" and isinstance(data.get("budget"), dict) else None
        st_ok, st_reason, _ = check_run_budget_state(eff_state, st_budget)
        if not st_ok:
            errors.append(f"[{resolved_type}] run state halt: stop_reason={st_reason} ({eff_state})")

    return len(errors) == 0, errors, data


def _normalize_scope_path(path: str) -> str:
    norm = path.strip()
    while norm.startswith("./"):
        norm = norm[2:]
    return norm.rstrip("/")


def _matches_write_scope(rel_path: str, write_scope: list[str]) -> bool:
    norm = _normalize_scope_path(rel_path)
    if not norm:
        return False
    for entry in write_scope:
        if not isinstance(entry, str):
            continue
        scope = _normalize_scope_path(entry)
        if not scope:
            continue
        if norm == scope or norm.startswith(scope + "/"):
            return True
    return False


def check_scope(
    task_request_path: Path,
    repo_dir: Path,
    base_sha: str | None = None,
    target_revision: str | None = None,
) -> tuple[bool, list[str], dict[str, Any]]:
    ok, pkt_errors, data = validate_packet(task_request_path, packet_type="TaskRequest")
    if not ok:
        return False, pkt_errors, {"changed_files": [], "violations": []}

    effective_base = base_sha or data["base_sha"]
    write_scope: list[str] = data["write_scope"]
    diff_cmd = ["git", "-C", str(repo_dir), "-c", "core.quotePath=false", "diff", "--name-only", "-z", effective_base]
    if target_revision:
        diff_cmd.append(target_revision)

    try:
        diff_out = subprocess.check_output(diff_cmd, stderr=subprocess.PIPE, text=True, timeout=10)
    except (subprocess.SubprocessError, OSError) as exc:
        return False, [f"git diff failed: {exc}"], {"changed_files": [], "violations": []}

    changed = [p for p in diff_out.split("\0") if p]
    if not target_revision:
        try:
            untracked_out = subprocess.check_output(
                ["git", "-C", str(repo_dir), "-c", "core.quotePath=false", "ls-files", "--others", "--exclude-standard", "-z"],
                stderr=subprocess.PIPE,
                text=True,
                timeout=10,
            )
            for p in untracked_out.split("\0"):
                if p and p not in changed:
                    changed.append(p)
        except (subprocess.SubprocessError, OSError) as exc:
            return False, [f"git ls-files failed: {exc}"], {"changed_files": changed, "violations": []}

    violations = [p for p in changed if not _matches_write_scope(p, write_scope)]
    errors = [f"out-of-scope file modified: {v}" for v in violations]
    return len(violations) == 0, errors, {"changed_files": changed, "violations": violations}


def append_benchmark(home: Path, record: dict[str, Any]) -> Path:
    sdir = ensure_state_dir(home)
    bfile = sdir / "benchmarks.jsonl"
    payload: dict[str, Any] = {
        "ts": record.get("ts") or datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
        "role": record.get("role", "unknown"),
        "model": record.get("model", "unknown"),
        "host": record.get("host", "unknown"),
        "task_type": record.get("task_type", "unknown"),
        "hitl_turns": int(record.get("hitl_turns", 0)),
        "schema_valid": None if record.get("schema_valid") is None else bool(record["schema_valid"]),
        "scope_violations": int(record.get("scope_violations", 0)),
        "defects_caught": int(record.get("defects_caught", 0)),
        "verdict_agreed": None if record.get("verdict_agreed") is None else bool(record["verdict_agreed"]),
        "latency_s": float(record.get("latency_s", 0.0)),
    }
    if record.get("cache_cohort") is not None:
        payload["cache_cohort"] = record["cache_cohort"]
    if record.get("input_tokens") is not None:
        in_tok = int(record["input_tokens"])
        read_tok = int(record.get("cached_read_tokens") or 0)
        write_tok = int(record.get("cache_write_tokens") or 0)
        payload["input_tokens"] = in_tok
        payload["cached_read_tokens"] = read_tok
        payload["cache_write_tokens"] = write_tok
        payload["cache_hit_rate"] = round(read_tok / in_tok, 4) if in_tok > 0 else None
    for s_field in ("run_id", "trace_id", "prompt_sha256", "tool_schema_sha256", "stop_reason"):
        if record.get(s_field) is not None:
            payload[s_field] = str(record[s_field])
    if record.get("output_tokens") is not None:
        payload["output_tokens"] = int(record["output_tokens"])
    if record.get("cost_usd") is not None:
        payload["cost_usd"] = float(record["cost_usd"])
    line = json.dumps(payload, ensure_ascii=False) + "\n"
    lock_path = sdir / ".benchmarks.lock"
    with open(lock_path, "w", encoding="utf-8") as lf:
        fcntl.flock(lf.fileno(), fcntl.LOCK_EX)
        try:
            with open(bfile, "a", encoding="utf-8") as bf:
                bf.write(line)
                bf.flush()
                os.fsync(bf.fileno())
            os.chmod(bfile, 0o600)
        finally:
            fcntl.flock(lf.fileno(), fcntl.LOCK_UN)
    return bfile


def cmd_doctor(home: Path, skip_repo_validate: bool = False, check_runtime: bool = False, repo: Path | None = None) -> int:
    errors: list[str] = []
    unreadable: list[str] = []
    specs = host_specs(home)

    def check_host(name: str, spec: dict[str, Any]) -> None:
        root_file: Path = spec["root_instruction"]
        if not root_file.is_file():
            errors.append(f"[{name}] missing compiled root instruction: {root_file}")
        else:
            text = root_file.read_text(encoding="utf-8")
            if GENERATED_HEADER.strip() not in text:
                errors.append(f"[{name}] missing generated header in {root_file}")
            for marker in ("# Core Working Preferences", "# 응답 형식"):
                cnt = text.count(marker)
                if cnt == 0:
                    errors.append(f"[{name}] required section '{marker}' missing in {root_file}")
                elif cnt > 1:
                    errors.append(f"[{name}] duplicate section '{marker}' ({cnt}x) in {root_file}")

        for retired in spec["retired_files"]:
            if retired.exists() or retired.is_symlink():
                errors.append(f"[{name}] retired duplicate file still exists: {retired}")

        roles_dir: Path = spec["roles_dir"]
        expected_roles = [
            "orchestrator.md",
            "implementer.md",
            "reviewer.md",
            "scout.md",
            "CONTRACTS.md",
            "ROUTING.md",
            "TOOLCHAIN.md",
        ]
        if (CORE_DIR / "MEMORY.md").is_file():
            expected_roles.append("MEMORY.md")
        for expected in expected_roles:
            if not (roles_dir / expected).is_file():
                errors.append(f"[{name}] missing managed role/protocol file: {roles_dir / expected}")

        hooks_file: Path = spec["hooks_file"]
        coverage = dict.fromkeys(("sync", "guard", "budget", "telemetry"), "unknown")
        try:
            hdata = load_json_file(hooks_file)
            if spec["hooks_kind"] == "antigravity":
                for feature in coverage:
                    cfg = hdata.get(f"ai-harness-{feature}")
                    coverage[feature] = "present" if isinstance(cfg, dict) and cfg.get("enabled") is True else "absent"
                expected_keys = [
                    ANTIGRAVITY_HOOK_KEY,
                    ANTIGRAVITY_GUARD_KEY,
                    ANTIGRAVITY_BUDGET_KEY,
                ]
                if _telemetry_enabled():
                    expected_keys.append(ANTIGRAVITY_TELEMETRY_KEY)
                for hkey in expected_keys:
                    if hkey not in hdata:
                        errors.append(f"[{name}] missing {hkey} hook in {hooks_file}")
                    elif not isinstance(hdata.get(hkey), dict) or hdata[hkey].get("enabled") is not True:
                        errors.append(f"[{name}] {hkey} hook must have enabled=true in {hooks_file}")
                guard_cfg = hdata.get(ANTIGRAVITY_GUARD_KEY, {})
                if isinstance(guard_cfg, dict) and "PreToolUse" in guard_cfg:
                    pre_list = guard_cfg.get("PreToolUse", [])
                    if not isinstance(pre_list, list) or not any(
                        isinstance(g, dict) and "matcher" in g and isinstance(g.get("hooks"), list)
                        for g in pre_list
                    ):
                        errors.append(f"[{name}] {ANTIGRAVITY_GUARD_KEY}.PreToolUse must use grouped matcher/hooks schema")
                if _telemetry_enabled():
                    tel_cfg = hdata.get(ANTIGRAVITY_TELEMETRY_KEY, {})
                    if isinstance(tel_cfg, dict) and "PostToolUse" in tel_cfg:
                        post_list = tel_cfg.get("PostToolUse", [])
                        if not isinstance(post_list, list) or not any(
                            isinstance(g, dict) and "matcher" in g and isinstance(g.get("hooks"), list)
                            for g in post_list
                        ):
                            errors.append(f"[{name}] {ANTIGRAVITY_TELEMETRY_KEY}.PostToolUse must use grouped matcher/hooks schema")
            else:
                def has_hook_marker(event_name: str, marker: str) -> bool:
                    groups = hdata.get("hooks", {}).get(event_name, [])
                    if not isinstance(groups, list):
                        return False
                    return any(
                        isinstance(g, dict)
                        and any(
                            isinstance(h, dict) and marker in str(h.get("command", ""))
                            for h in g.get("hooks", [])
                        )
                        for g in groups
                    )

                coverage.update(
                    sync="present" if has_hook_marker("SessionStart", HOOK_MARKER) else "absent",
                    guard="present" if has_hook_marker("PreToolUse", CLAUDE_GUARD_MARKER) else "absent",
                    budget="unsupported",
                    telemetry="present" if has_hook_marker("Stop", CLAUDE_TELEMETRY_MARKER) else "absent",
                )
                if coverage["sync"] == "absent":
                    errors.append(f"[{name}] missing {HOOK_MARKER} SessionStart hook in {hooks_file}")
                if spec["hooks_kind"] == "claude":
                    if coverage["guard"] == "absent":
                        errors.append(f"[{name}] missing {CLAUDE_GUARD_MARKER} PreToolUse hook in {hooks_file}")
                    if _telemetry_enabled() and coverage["telemetry"] == "absent":
                        errors.append(f"[{name}] missing {CLAUDE_TELEMETRY_MARKER} Stop hook in {hooks_file}")
        except PermissionError:
            raise
        except Exception as exc:
            errors.append(f"[{name}] invalid JSON in {hooks_file}: {exc}")
        finally:
            if check_runtime:
                fields = " ".join(f"{key}={value}" for key, value in coverage.items())
                print(f"[{spec['hooks_kind']}] hook config: {fields} (runtime execution unverified)")

        skills_dir: Path = spec["skills_dir"]
        if not (skills_dir / "anti-slop").exists():
            errors.append(f"[{name}] missing required default skill 'anti-slop' in {skills_dir}")
        managed_set = set(load_json_file(state_dir_for(home) / "manifest.json").get("managed_symlinks", []))
        if skills_dir.is_dir():
            for child in skills_dir.iterdir():
                if child.is_symlink() and not child.exists():
                    target_str = os.readlink(child)
                    rel = child.relative_to(home).as_posix()
                    if rel in managed_set or target_str.startswith(str(REPO_ROOT) + os.sep):
                        errors.append(f"[{name}] broken managed symlink: {child} -> {target_str}")
                    else:
                        print(f"[warn] [{name}] external broken symlink (not managed): {child} -> {target_str}", file=sys.stderr)

        if check_runtime and name == "gemini":
            for cfg in (spec["config_dir"] / "settings.json", home / ".gemini" / "settings.json"):
                if cfg.is_file():
                    raw_cfg = cfg.read_text(encoding="utf-8", errors="ignore")
                    if BANNED_GEMINI_MODEL_SUBSTR in raw_cfg.lower():
                        errors.append(f"[gemini] banned model '{BANNED_GEMINI_MODEL_SUBSTR}' configured in {cfg}")

    for name, spec in specs.items():
        try:
            check_host(name, spec)
        except PermissionError as exc:
            unreadable.append(f"[{name}] {exc}")

    broot = backup_root_for(home)
    try:
        if broot.is_dir():
            mode = stat.S_IMODE(broot.stat().st_mode)
            if mode != 0o700:
                errors.append(f"[backup] {broot} permissions {oct(mode)} != 0o700")
    except PermissionError as exc:
        unreadable.append(f"[backup] {exc}")

    if check_runtime and (REPO_ROOT / ".git").exists():
        diff_proc = subprocess.run(
            ["git", "-C", str(REPO_ROOT), "diff", "--quiet", "origin/main", "--", "harness/scripts", "scripts"],
            capture_output=True,
            text=True,
            check=False,
        )
        if diff_proc.returncode == 1:
            print("[warn] [kernel] local harness/scripts or scripts differs from origin/main", file=sys.stderr)

    if not skip_repo_validate:
        ok, out = validate_public_repo()
        if not ok:
            errors.append(f"[repo] validate_public_package.py failed: {out}")

    mem_target: Path | None = repo.resolve() if repo is not None else (REPO_ROOT if (not skip_repo_validate and (REPO_ROOT / ".ai-harness").is_dir()) else None)
    if mem_target is not None:
        _, mem_errs, mem_warns, _ = verify_memory(mem_target)
        for warn in mem_warns:
            print(f"[warn] [memory] {warn}", file=sys.stderr)
        for err in mem_errs:
            errors.append(f"[memory] {err}")

    if unreadable:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        for err in unreadable:
            print(f"UNREADABLE: {err}", file=sys.stderr)
        total = len(specs)
        bad = len({u.split("]")[0] for u in unreadable})
        print(
            f"INCOMPLETE: doctor accessible={max(total - bad, 0)} unreadable={bad} of {total} targets "
            f"(home={home}); grant access and rerun",
            file=sys.stderr,
        )
        return 1
    if errors:
        for err in errors:
            print(f"FAIL: {err}", file=sys.stderr)
        return 1
    print(f"PASS: doctor verified 3 hosts (home={home})")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Multi-model SSOT agent harness CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_home(p: argparse.ArgumentParser) -> None:
        p.add_argument("--home", default=str(Path.home()), help="Target home directory")

    p_install = sub.add_parser("install", help="Backup, sync upstream skills, sync hosts, and run doctor")
    add_home(p_install)
    p_install.add_argument("--skip-upstream", action="store_true", help="Skip cloning/updating upstream skills")
    p_install.add_argument("--skip-hooks", action="store_true", help="Skip merging SessionStart hooks")
    p_install.add_argument("--skip-repo-validate", action="store_true", help="Skip validate_public_package.py in doctor")

    p_backup = sub.add_parser("backup", help="Create chmod-hardened snapshot backup of host configs")
    add_home(p_backup)
    p_backup.add_argument("--quiet", action="store_true")

    p_restore = sub.add_parser("restore", help="Restore host configs from a backup snapshot")
    add_home(p_restore)
    p_restore.add_argument("timestamp", nargs="?", default="latest", help="Backup timestamp or 'latest'")
    p_restore.add_argument("--quiet", action="store_true")

    p_sync = sub.add_parser("sync", help="Compile host instructions, copy roles, link skills, merge hooks")
    add_home(p_sync)
    p_sync.add_argument("--skip-hooks", action="store_true")
    p_sync.add_argument("--quiet", action="store_true")

    p_doctor = sub.add_parser("doctor", help="Verify host configs, symlinks, hooks, and repo hygiene")
    add_home(p_doctor)
    p_doctor.add_argument("--skip-repo-validate", action="store_true")
    p_doctor.add_argument("--check-runtime", action="store_true", help="Check host settings for banned model overrides")
    p_doctor.add_argument("--repo", default=None, help="Optional repository path to run memory/handoff hygiene checks")

    p_memory_verify = sub.add_parser("memory-verify", help="Verify .ai-harness/memory and .ai-harness/handoffs hygiene")
    p_memory_verify.add_argument("--repo", default=".", help="Target repository directory (default: cwd)")
    p_memory_verify.add_argument("--strict-ttl", action="store_true", help="Treat expired ttl_days entries as errors")
    p_memory_verify.add_argument("--json", dest="emit_json", action="store_true", help="Emit JSON output")

    p_validate = sub.add_parser("validate-packet", help="Validate a CONTRACTS.md JSON envelope and artifact hashes")
    p_validate.add_argument("packet_file", help="Path to JSON envelope file")
    p_validate.add_argument("--type", dest="packet_type", choices=sorted(PACKET_SPECS.keys()), default=None)
    p_validate.add_argument("--base-dir", default=None, help="Allowed base directory for shared_prefix_ref and artifact resolution")
    p_validate.add_argument(
        "--state-file",
        default=None,
        help="Run state JSON (default: .work/handoffs/<run_id>/.state.json under cwd when it exists)",
    )
    p_validate.add_argument(
        "--implementer-packet",
        default=None,
        help="Optional ReturnPacket JSON to cross-check ReviewVerdict revision and verifier independence",
    )
    p_validate.add_argument("--log-benchmark", action="store_true", help="Append observation to benchmarks.jsonl")
    add_home(p_validate)
    p_validate.add_argument("--role", default=None)
    p_validate.add_argument("--model", default=None)
    p_validate.add_argument("--host", default="unknown")
    p_validate.add_argument("--task-type", default="unknown")
    p_validate.add_argument("--hitl-turns", type=int, default=0)
    p_validate.add_argument("--scope-violations", type=int, default=0)
    p_validate.add_argument("--defects-caught", type=int, default=0)
    p_validate.add_argument("--verdict-agreed", action=argparse.BooleanOptionalAction, default=True)
    p_validate.add_argument("--latency-s", type=float, default=0.0)
    p_validate.add_argument("--cache-cohort", choices=sorted(CACHE_COHORTS), default=None)
    p_validate.add_argument("--input-tokens", type=int, default=None)
    p_validate.add_argument("--cached-read-tokens", type=int, default=None)
    p_validate.add_argument("--cache-write-tokens", type=int, default=None)
    p_validate.add_argument("--run-id", default=None)
    p_validate.add_argument("--trace-id", default=None)
    p_validate.add_argument("--prompt-sha256", default=None)
    p_validate.add_argument("--tool-schema-sha256", default=None)
    p_validate.add_argument("--stop-reason", choices=sorted(STOP_REASONS), default=None)
    p_validate.add_argument("--output-tokens", type=int, default=None)
    p_validate.add_argument("--cost-usd", type=float, default=None)

    p_freeze = sub.add_parser("freeze-prefix", help="Freeze deterministic XML shared_prefix_ref snapshot")
    p_freeze.add_argument("--output", required=True, help="Output XML file path")
    p_freeze.add_argument("--input", dest="inputs", nargs="+", required=True, help="Input file paths")
    p_freeze.add_argument("--root", default=None, help="Allowed containment root directory (default: cwd)")
    p_freeze.add_argument("--max-bytes", type=int, default=DEFAULT_FREEZE_MAX_BYTES)
    p_freeze.add_argument("--sort", action="store_true", help="Sort input paths lexicographically")

    p_scope = sub.add_parser("check-scope", help="Verify git diff against TaskRequest write_scope")
    p_scope.add_argument("task_request_file", help="Path to TaskRequest JSON file")
    p_scope.add_argument("--repo", default=".", help="Target git repository path")
    p_scope.add_argument("--base-sha", default=None, help="Override base_sha from TaskRequest")
    p_scope.add_argument("--target-revision", default=None, help="Optional frozen target revision")

    p_hook = sub.add_parser("hook-sync", help="Non-blocking SessionStart auto-sync hook")
    add_home(p_hook)
    p_hook.add_argument("--json", dest="emit_json", action="store_true", help="Print {} JSON on stdout")
    p_hook.add_argument(
        "--ttl",
        type=int,
        default=int(os.environ.get("AI_HARNESS_SYNC_TTL", str(DEFAULT_TTL_SECONDS))),
        help="Minimum seconds between background syncs",
    )
    p_hook.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)

    p_guard = sub.add_parser("hook-guard", help="PreToolUse guardrail hook (Antigravity / Claude)")
    add_home(p_guard)
    p_guard.add_argument("--host", choices=("antigravity", "claude"), default="antigravity")

    p_budget = sub.add_parser("hook-budget", help="Antigravity PreInvocation/Stop loop-budget hook")
    add_home(p_budget)
    p_budget.add_argument("--event", choices=("PreInvocation", "Stop"), default=None)
    p_budget.add_argument("--max-iterations", type=int, default=None)

    p_telemetry = sub.add_parser("hook-telemetry", help="PostToolUse/Stop redacted trace hook (Antigravity / Claude)")
    add_home(p_telemetry)
    p_telemetry.add_argument("--event", choices=("PostToolUse", "Stop"), default=None)
    p_telemetry.add_argument("--host", choices=("antigravity", "claude"), default="antigravity")

    p_update_state = sub.add_parser("update-state", help="Update stateful run budget/strike state")
    p_update_state.add_argument("--run-id", required=True, help="Run ID matching RUN_ID_RE")
    p_update_state.add_argument("--repo", default=".", help="Target repository directory (default: cwd)")
    strike_grp = p_update_state.add_mutually_exclusive_group()
    strike_grp.add_argument("--strike", action="store_true", help="Increment consecutive_failures by 1")
    strike_grp.add_argument("--inc-strikes", type=int, nargs="?", const=1, default=0)
    strike_grp.add_argument("--reset-strikes", action="store_true", help="Reset consecutive_failures to 0")
    iteration_grp = p_update_state.add_mutually_exclusive_group()
    iteration_grp.add_argument("--iterations", type=int, default=None, help="Set iterations count")
    iteration_grp.add_argument("--inc-iterations", type=int, nargs="?", const=1, default=0)
    p_update_state.add_argument("--tokens-used", type=int, default=None, help="Set tokens_used count")
    p_update_state.add_argument("--cost-usd", type=float, default=None, help="Set cost_usd amount")
    p_update_state.add_argument("--elapsed-s", type=float, default=None, help="Set elapsed_s duration")

    args = parser.parse_args(argv)
    home = Path(args.home).expanduser().resolve() if hasattr(args, "home") else Path.home().resolve()

    if args.command == "backup":
        cmd_backup(home, quiet=args.quiet)
        return 0
    if args.command == "restore":
        cmd_restore(home, args.timestamp, quiet=args.quiet)
        return 0
    if args.command == "sync":
        cmd_sync(home, skip_hooks=args.skip_hooks, quiet=args.quiet)
        return 0
    if args.command == "doctor":
        return cmd_doctor(
            home,
            skip_repo_validate=args.skip_repo_validate,
            check_runtime=args.check_runtime,
            repo=Path(args.repo) if args.repo else None,
        )
    if args.command == "memory-verify":
        ok, errs, warns, summary = verify_memory(Path(args.repo), strict_ttl=args.strict_ttl)
        if args.emit_json:
            print(json.dumps({"ok": ok, "errors": errs, "warnings": warns, "summary": summary}, ensure_ascii=False))
        else:
            for warn in warns:
                print(f"[warn] {warn}", file=sys.stderr)
            for err in errs:
                print(f"FAIL: {err}", file=sys.stderr)
            if ok:
                print(
                    f"PASS: verified {summary['memory_files']} memory file(s) and "
                    f"{summary['handoff_files']} handoff file(s)"
                )
        return 0 if ok else 1
    if args.command == "freeze-prefix":
        try:
            res = freeze_prefix(
                args.inputs,
                Path(args.output),
                root=Path(args.root) if args.root else None,
                max_bytes=args.max_bytes,
                sort_inputs=args.sort,
            )
        except (ValueError, FileNotFoundError, OSError) as exc:
            print(f"FAIL: {exc}", file=sys.stderr)
            return 1
        for warn in res["warnings"]:
            print(f"[warn] {warn}", file=sys.stderr)
        print(json.dumps(res, ensure_ascii=False))
        return 0
    if args.command == "validate-packet":
        base_dir = Path(args.base_dir) if args.base_dir else None
        ok, errs, data = validate_packet(
            Path(args.packet_file),
            packet_type=args.packet_type,
            base_dir=base_dir,
            state_file=Path(args.state_file) if args.state_file else None,
            implementer_packet=Path(args.implementer_packet) if args.implementer_packet else None,
        )
        if args.log_benchmark:
            cm = data.get("cache_metrics") if isinstance(data.get("cache_metrics"), dict) else {}
            in_tok = args.input_tokens if args.input_tokens is not None else cm.get("input_tokens")
            read_tok = args.cached_read_tokens if args.cached_read_tokens is not None else cm.get("cached_read_tokens")
            write_tok = args.cache_write_tokens if args.cache_write_tokens is not None else cm.get("cache_write_tokens")
            append_benchmark(
                home,
                {
                    "role": args.role or data.get("role", "unknown"),
                    "model": args.model or data.get("model_used") or data.get("reviewer_model", "unknown"),
                    "host": args.host,
                    "task_type": args.task_type,
                    "hitl_turns": args.hitl_turns,
                    "schema_valid": ok,
                    "scope_violations": args.scope_violations,
                    "defects_caught": args.defects_caught or len(data.get("critical_findings", [])),
                    "verdict_agreed": args.verdict_agreed,
                    "latency_s": args.latency_s,
                    "cache_cohort": args.cache_cohort or data.get("cache_cohort"),
                    "input_tokens": in_tok,
                    "cached_read_tokens": read_tok,
                    "cache_write_tokens": write_tok,
                    "run_id": args.run_id if args.run_id is not None else data.get("run_id"),
                    "trace_id": args.trace_id if args.trace_id is not None else data.get("trace_id"),
                    "prompt_sha256": args.prompt_sha256 if args.prompt_sha256 is not None else data.get("prompt_sha256"),
                    "tool_schema_sha256": args.tool_schema_sha256 if args.tool_schema_sha256 is not None else data.get("tool_schema_sha256"),
                    "stop_reason": args.stop_reason if args.stop_reason is not None else data.get("stop_reason"),
                    "output_tokens": args.output_tokens if args.output_tokens is not None else data.get("output_tokens"),
                    "cost_usd": args.cost_usd if args.cost_usd is not None else data.get("cost_usd"),
                },
            )
        if not ok:
            for err in errs:
                print(f"FAIL: {err}", file=sys.stderr)
            return 1
        print(f"PASS: valid packet ({args.packet_file})")
        return 0
    if args.command == "check-scope":
        ok, errs, info = check_scope(
            Path(args.task_request_file),
            Path(args.repo).resolve(),
            base_sha=args.base_sha,
            target_revision=args.target_revision,
        )
        if not ok:
            for err in errs:
                print(f"FAIL: {err}", file=sys.stderr)
            return 1
        print(f"PASS: {len(info['changed_files'])} changed file(s) within write_scope")
        return 0
    if args.command == "hook-sync":
        return cmd_hook_sync(home, emit_json=args.emit_json, ttl=args.ttl, worker=args.worker)
    if args.command == "hook-guard":
        return cmd_hook_guard(home, host=args.host)
    if args.command == "hook-budget":
        return cmd_hook_budget(home, event_kind=args.event, max_iterations=args.max_iterations)
    if args.command == "hook-telemetry":
        return cmd_hook_telemetry(home, event_kind=args.event, host=args.host)
    if args.command == "update-state":
        if not RUN_ID_RE.match(args.run_id):
            print(f"FAIL: invalid run_id={args.run_id!r}", file=sys.stderr)
            return 1
        st_path = run_state_path(Path(args.repo).resolve(), args.run_id)
        updates: dict[str, Any] = {}
        if min(args.inc_strikes, args.inc_iterations) < 0:
            parser.error("increments must be non-negative")
        if args.reset_strikes:
            updates["consecutive_failures"] = 0
        if args.iterations is not None:
            updates["iterations"] = args.iterations
        if args.tokens_used is not None:
            updates["tokens_used"] = args.tokens_used
        if args.cost_usd is not None:
            updates["cost_usd"] = args.cost_usd
        if args.elapsed_s is not None:
            updates["elapsed_s"] = args.elapsed_s
        state = update_run_budget_state(
            st_path, updates, inc_strikes=1 if args.strike else args.inc_strikes, inc_iterations=args.inc_iterations,
        )
        print(json.dumps({"run_id": args.run_id, "state_file": str(st_path), "state": state}, ensure_ascii=False))
        return 0
    if args.command == "install":
        cmd_backup(home)
        if not args.skip_upstream:
            sync_upstream_repos(home)
        cmd_sync(home, skip_hooks=args.skip_hooks)
        return cmd_doctor(home, skip_repo_validate=args.skip_repo_validate)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
