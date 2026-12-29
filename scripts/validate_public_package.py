#!/usr/bin/env python3
"""Check the public skill package for structural and privacy mistakes."""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path, PurePosixPath
from typing import Any
from urllib.parse import unquote, urlsplit

try:
    import yaml
except ImportError:
    yaml = None


class YamlParseError(ValueError):
    """Raised when YAML metadata cannot be parsed."""


def _parse_simple_scalar(raw: str, lineno: int) -> Any:
    if raw.startswith('"'):
        i = 1
        escaped = False
        while i < len(raw):
            ch = raw[i]
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                break
            i += 1
        else:
            raise YamlParseError(f"line {lineno}: unterminated double-quoted string")
        trailing = raw[i + 1 :].strip()
        if trailing and not trailing.startswith("#"):
            raise YamlParseError(f"line {lineno}: unexpected content after quoted string")
        try:
            return json.loads(raw[: i + 1])
        except json.JSONDecodeError as exc:
            raise YamlParseError(f"line {lineno}: invalid double-quoted string: {exc}") from exc

    if raw.startswith("'"):
        chars: list[str] = []
        i = 1
        while i < len(raw):
            ch = raw[i]
            if ch == "'":
                if i + 1 < len(raw) and raw[i + 1] == "'":
                    chars.append("'")
                    i += 2
                    continue
                break
            chars.append(ch)
            i += 1
        else:
            raise YamlParseError(f"line {lineno}: unterminated single-quoted string")
        trailing = raw[i + 1 :].strip()
        if trailing and not trailing.startswith("#"):
            raise YamlParseError(f"line {lineno}: unexpected content after quoted string")
        return "".join(chars)

    comment_idx = raw.find(" #")
    val = raw[:comment_idx].rstrip() if comment_idx >= 0 else raw.rstrip()
    if ": " in val or val.endswith(":"):
        raise YamlParseError(f"line {lineno}: mapping value not allowed in unquoted scalar")
    lower = val.lower()
    if lower == "true":
        return True
    if lower == "false":
        return False
    if lower in ("null", "~"):
        return None
    return val


def _parse_simple_yaml(text: str) -> Any:
    """Stdlib fallback parser for indentation-based YAML mappings used in skill metadata."""
    root: dict[str, Any] = {}
    stack: list[tuple[int, dict[str, Any]]] = []
    pending: tuple[int, dict[str, Any], str] | None = None

    for lineno, raw_line in enumerate(text.splitlines(), start=1):
        line = raw_line.rstrip("\r\n")
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        if stripped in ("---", "...") and line == stripped:
            continue

        leading_len = len(line) - len(line.lstrip(" \t"))
        leading = line[:leading_len]
        if "\t" in leading:
            raise YamlParseError(f"line {lineno}: tab characters are not allowed for indentation")
        indent = len(leading)

        if pending is not None:
            p_indent, p_dict, p_key = pending
            if indent > p_indent:
                child: dict[str, Any] = {}
                p_dict[p_key] = child
                stack.append((indent, child))
            pending = None

        if not stack:
            stack.append((indent, root))
        else:
            while len(stack) > 1 and stack[-1][0] > indent:
                stack.pop()
            if stack[-1][0] != indent:
                raise YamlParseError(f"line {lineno}: inconsistent indentation")

        colon_idx = -1
        in_quote: str | None = None
        escaped = False
        for idx, ch in enumerate(stripped):
            if in_quote:
                if escaped:
                    escaped = False
                elif in_quote == '"' and ch == "\\":
                    escaped = True
                elif ch == in_quote:
                    in_quote = None
                continue
            if ch in ('"', "'"):
                in_quote = ch
                continue
            if ch == ":" and (idx + 1 == len(stripped) or stripped[idx + 1] in (" ", "\t")):
                colon_idx = idx
                break
        if colon_idx < 0:
            raise YamlParseError(f"line {lineno}: expected 'key: value' mapping entry")

        raw_key = stripped[:colon_idx].strip()
        if not raw_key:
            raise YamlParseError(f"line {lineno}: empty mapping key")
        key = _parse_simple_scalar(raw_key, lineno) if raw_key[0] in ('"', "'") else raw_key
        if not isinstance(key, str) or not key:
            raise YamlParseError(f"line {lineno}: mapping key must be a non-empty string")

        raw_val = stripped[colon_idx + 1 :].strip()
        current = stack[-1][1]
        if not raw_val or raw_val.startswith("#"):
            current[key] = None
            pending = (indent, current, key)
        else:
            current[key] = _parse_simple_scalar(raw_val, lineno)

    return root if stack else None


def load_yaml(text: str) -> Any:
    if yaml is not None:
        try:
            return yaml.safe_load(text)
        except yaml.YAMLError as exc:
            raise YamlParseError(str(exc)) from exc
    return _parse_simple_yaml(text)


ROOT = Path(__file__).resolve().parents[1]
SKILLS = (
    "skills/anti-slop",
    "skills/ask-to-chatgpt",
    "skills/ask-to-gemini",
    "skills/debate-models",
    "skills/enhance-prompt",
    "skills/evaluate-with-rubric",
    "skills/sdlc-stage-rubrics",
    "skills/interview-for-requirements",
    "skills/root-cause-analysis",
    "skills/spec-driven-development/00-orchestration/sdd-00-orchestrate-implementation",
    "skills/spec-driven-development/01-plan/sdd-01-plan-repository-implementation",
    "skills/spec-driven-development/02-assessment/sdd-02-assess-implementation-spec",
    "skills/spec-driven-development/03-execution-and-verification/sdd-03-execute-implementation-plan",
    "skills/spec-driven-development/04-independent-verification/sdd-04-verify-implementation-independently",
    "skills/spec-driven-development/05-release-readiness/sdd-05-assess-release-readiness",
    "skills/spec-driven-development/06-operation-and-handover/sdd-06-operate-and-handover",
)
REQUIRED_ROOT_FILES = ("README.md", "LICENSE", ".gitignore")
MARKDOWN_LINK = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
USER_PATH = re.compile(r"(?:/Users/[A-Za-z0-9._-]+|/home/[A-Za-z0-9._-]+|[A-Za-z]:\\Users\\[^\\\s]+)")
MERGE_CONFLICT_MARKER = re.compile(r"^(?:<{7} |={7}\r?$|>{7} )", re.MULTILINE)
KEBAB_CASE_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
SDD_SKILL_NAME_RE = re.compile(r"^sdd-[0-9]{2}-[a-z0-9]+(?:-[a-z0-9]+)*$")
DESCRIPTION_TRIGGER_RE = re.compile(r"\b(?:use\s+(?:when|to|for|on)|trigger|invoke)\b", re.IGNORECASE)
BINARY_RUBRIC_DRIFT_RE = re.compile(
    r'(?:"status"\s*:\s*"SCORED"|"weighted_score"|"max_achievable_score"|'
    r'Rubric Version:\s*1\.0\.0|\b\d+(?:\.\d+)?/100\b|\bscore differences\s*>=|\braw scores\b)'
)
BINARY_RUBRIC_DOC_PREFIXES = (
    "skills/sdlc-stage-rubrics/",
    "skills/spec-driven-development/02-assessment/",
)
TRAVERSAL_IGNORED = {".git", ".venv", ".work"}
PUBLIC_EXCLUDED_PARTS = {".sdd-local", "assessment-output", "career-management"}
LINK_EXCLUDED_PARTS = PUBLIC_EXCLUDED_PARTS | {".work", ".venv"}
CACHE_PARTS = {"__pycache__", ".pytest_cache"}
NON_PACKAGE_PARTS = TRAVERSAL_IGNORED | PUBLIC_EXCLUDED_PARTS | CACHE_PARTS


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def package_files() -> list[Path]:
    return [
        path
        for path in ROOT.rglob("*")
        if path.is_file()
        and not any(part in NON_PACKAGE_PARTS for part in path.relative_to(ROOT).parts)
    ]


def check_frontmatter(path: Path, errors: list[str]) -> None:
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---\n"):
        fail(errors, f"missing YAML frontmatter: {path.relative_to(ROOT)}")
        return
    closing = text.find("\n---\n", 4)
    if closing < 0:
        fail(errors, f"unterminated YAML frontmatter: {path.relative_to(ROOT)}")
        return
    try:
        data = load_yaml(text[4:closing])
    except YamlParseError as exc:
        fail(errors, f"invalid frontmatter in {path.relative_to(ROOT)}: {exc}")
        return
    if not isinstance(data, dict):
        fail(errors, f"frontmatter must be a mapping: {path.relative_to(ROOT)}")
        return
    expected_name = path.parent.name
    if data.get("name") != expected_name:
        fail(errors, f"frontmatter name must match folder {expected_name}: {path.relative_to(ROOT)}")
    desc = data.get("description")
    if not isinstance(desc, str) or not desc.strip():
        fail(errors, f"frontmatter description is missing: {path.relative_to(ROOT)}")
    elif not DESCRIPTION_TRIGGER_RE.search(desc):
        fail(errors, f"frontmatter description must include invocation trigger (e.g. 'Use when...'): {path.relative_to(ROOT)}")


def check_skill_naming(skill: str, errors: list[str]) -> None:
    folder_name = PurePosixPath(skill).name
    if skill.startswith("skills/spec-driven-development/"):
        if not SDD_SKILL_NAME_RE.match(folder_name):
            fail(errors, f"SDD skill folder must match sdd-XX-<kebab-case>: {skill}")
    elif not KEBAB_CASE_RE.match(folder_name):
        fail(errors, f"skill folder must be kebab-case: {skill}")


def _is_import_error_handler(handler: ast.ExceptHandler) -> bool:
    exc = handler.type
    if isinstance(exc, ast.Name):
        return exc.id in {"ImportError", "ModuleNotFoundError"}
    if isinstance(exc, ast.Tuple):
        return any(isinstance(elt, ast.Name) and elt.id in {"ImportError", "ModuleNotFoundError"} for elt in exc.elts)
    return False


def _owning_skill_has_requirements(path: Path) -> bool:
    cur = path.parent
    while cur != ROOT and cur != cur.parent:
        if (cur / "SKILL.md").is_file():
            return (cur / "requirements.txt").is_file()
        cur = cur.parent
    return False


def check_stdlib_only_imports(path: Path, text: str, errors: list[str]) -> None:
    rel = path.relative_to(ROOT).as_posix()
    if not (rel.startswith("scripts/") or rel.startswith("harness/scripts/") or "/scripts/" in rel):
        return
    if rel.startswith("skills/") and _owning_skill_has_requirements(path):
        return
    try:
        tree = ast.parse(text, filename=rel)
    except SyntaxError as exc:
        fail(errors, f"syntax error in {rel}:{exc.lineno}: {exc.msg}")
        return
    siblings = {sibling.stem for sibling in path.parent.glob("*.py")}
    allowed = sys.stdlib_module_names | {"__future__"} | siblings

    def visit(node: ast.AST, in_optional_import: bool = False) -> None:
        if isinstance(node, ast.Try):
            handles_imp = any(_is_import_error_handler(h) for h in node.handlers)
            for stmt in node.body:
                visit(stmt, in_optional_import or handles_imp)
            for handler in node.handlers:
                for stmt in handler.body:
                    visit(stmt, in_optional_import)
            for stmt in node.orelse + node.finalbody:
                visit(stmt, in_optional_import)
            return
        if not in_optional_import:
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    if top not in allowed:
                        fail(errors, f"non-stdlib import '{top}' without requirements.txt in {rel}:{node.lineno}")
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                top = node.module.split(".")[0]
                if top not in allowed:
                    fail(errors, f"non-stdlib import '{top}' without requirements.txt in {rel}:{node.lineno}")
        for child in ast.iter_child_nodes(node):
            visit(child, in_optional_import)

    visit(tree)


def check_links(path: Path, text: str, errors: list[str]) -> None:
    for raw_target in MARKDOWN_LINK.findall(text):
        target = raw_target.strip().strip("<>")
        parsed = urlsplit(target)
        if parsed.scheme or target.startswith("#"):
            continue
        local = unquote(parsed.path)
        if not local:
            continue
        if any(part in LINK_EXCLUDED_PARTS for part in PurePosixPath(local).parts):
            fail(errors, f"public Markdown link targets a local-only path in {path.relative_to(ROOT)}: {target}")
            continue
        resolved = (path.parent / local).resolve()
        if not resolved.exists():
            fail(errors, f"broken Markdown link in {path.relative_to(ROOT)}: {target}")


def check_binary_rubric_drift(path: Path, text: str, errors: list[str]) -> None:
    rel = path.relative_to(ROOT).as_posix()
    if "/tests/fixtures/" in rel:
        return
    if any(rel.startswith(prefix) for prefix in BINARY_RUBRIC_DOC_PREFIXES):
        match = BINARY_RUBRIC_DRIFT_RE.search(text)
        if match:
            fail(errors, f"stale numeric-scoring rubric artifact '{match.group(0)}' in binary-mode doc: {rel}")


def main() -> int:
    errors: list[str] = []
    for name in REQUIRED_ROOT_FILES:
        if not (ROOT / name).is_file():
            fail(errors, f"missing root file: {name}")

    if (ROOT / "career-management").exists():
        fail(errors, "career-management is local-only and cannot be packaged from this worktree")

    readme_text = (ROOT / "README.md").read_text(encoding="utf-8") if (ROOT / "README.md").is_file() else ""
    for skill in SKILLS:
        check_skill_naming(skill, errors)
        directory = ROOT / skill
        skill_file = directory / "SKILL.md"
        if not directory.is_dir() or not skill_file.is_file():
            fail(errors, f"missing skill folder or SKILL.md: {skill}")
            continue
        if f"{skill}/SKILL.md" not in readme_text:
            fail(errors, f"skill missing from README.md catalog: {skill}")
        check_frontmatter(skill_file, errors)
        metadata = directory / "agents" / "openai.yaml"
        if not metadata.is_file():
            fail(errors, f"missing UI metadata: {metadata.relative_to(ROOT)}")
        else:
            try:
                data = load_yaml(metadata.read_text(encoding="utf-8"))
            except YamlParseError as exc:
                fail(errors, f"invalid UI metadata in {metadata.relative_to(ROOT)}: {exc}")
            else:
                interface = data.get("interface") if isinstance(data, dict) else None
                if not isinstance(interface, dict) or not interface.get("display_name") or not interface.get("short_description"):
                    fail(errors, f"incomplete UI metadata: {metadata.relative_to(ROOT)}")

    assessor = ROOT / "skills" / "spec-driven-development" / "02-assessment" / "sdd-02-assess-implementation-spec"
    manifest_path = assessor / "MANIFEST.txt"
    if manifest_path.is_file():
        listed = {line.strip() for line in manifest_path.read_text(encoding="utf-8").splitlines() if line.strip()}
        actual = {
            path.relative_to(assessor).as_posix()
            for path in assessor.rglob("*")
            if path.is_file() and path.name != "MANIFEST.txt"
            and not any(part in NON_PACKAGE_PARTS for part in path.relative_to(assessor).parts)
        }
        if listed != actual:
            fail(errors, f"Assessor MANIFEST.txt differs: missing={sorted(actual - listed)}, extra={sorted(listed - actual)}")
    else:
        fail(errors, "missing skills/spec-driven-development/02-assessment/sdd-02-assess-implementation-spec/MANIFEST.txt")

    files = package_files()
    registered = set(SKILLS)
    for path in files:
        if path.name == "SKILL.md":
            folder = path.parent.relative_to(ROOT).as_posix()
            if folder not in registered:
                fail(errors, f"unregistered skill folder (add it to SKILLS and README.md): {folder}")
    for path in files:
        relative = path.relative_to(ROOT)
        if path.suffix == ".pyc":
            fail(errors, f"cache file must not be packaged: {relative}")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if USER_PATH.search(text):
            fail(errors, f"personal absolute path found: {relative}")
        if MERGE_CONFLICT_MARKER.search(text):
            fail(errors, f"unresolved merge conflict marker found: {relative}")
        if path.suffix == ".json":
            try:
                json.loads(text)
            except json.JSONDecodeError as exc:
                fail(errors, f"invalid JSON in {relative}: {exc}")
        if path.suffix == ".yaml":
            try:
                load_yaml(text)
            except YamlParseError as exc:
                fail(errors, f"invalid YAML in {relative}: {exc}")
        if path.suffix == ".py":
            check_stdlib_only_imports(path, text, errors)
        if path.suffix == ".md":
            check_links(path, text, errors)
            check_binary_rubric_drift(path, text, errors)

    ignore_text = (ROOT / ".gitignore").read_text(encoding="utf-8") if (ROOT / ".gitignore").exists() else ""
    for required_pattern in ("__pycache__/", "*.py[cod]", ".pytest_cache/"):
        if required_pattern not in ignore_text:
            fail(errors, f".gitignore is missing {required_pattern}")

    if errors:
        for error in errors:
            print(f"FAIL: {error}", file=sys.stderr)
        return 1
    print(f"PASS: checked {len(files)} files across {len(SKILLS)} skills")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
