#!/usr/bin/env python3
"""Lightweight Stop / AfterAgent diff validator for ForgiaLab.

Checks:
1. Forbidden files in git working tree (.env*, keys, agent_log.txt, issue_body.md).
2. Backend 4-layer architecture violations in modified Python files under
   backend/app/api/ and backend/app/services/ using AST (no docstring false positives).
3. Potential hardcoded secrets in added diff lines (excluding test files).

Includes loop protection for both Antigravity and Gemini CLI.
Always outputs valid JSON to stdout and exits 0.
"""

from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

FORBIDDEN_BASENAMES = {"agent_log.txt", "issue_body.md"}
SENSITIVE_EXTENSIONS = (".pem", ".key", ".pfx", ".keystore", ".jks")
SECRET_PATTERNS = (
    ("Google API Key", re.compile(r"AIzaSy[0-9A-Za-z_-]{20,}")),
    ("GitHub Token", re.compile(r"gh[pousr]_[0-9A-Za-z]{20,}")),
    ("Private Key Block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    (
        "Hardcoded JWT",
        re.compile(r"eyJ[A-Za-z0-9_-]{20,}\.eyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{20,}"),
    ),
)


def emit(decision: str, reason: str | None = None) -> None:
    """Emit strict JSON output on stdout."""
    payload: dict[str, str] = {"decision": decision}
    if reason:
        payload["reason"] = reason
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")


def run_git(cwd: str, args: list[str]) -> subprocess.CompletedProcess[str] | None:
    """Run a git command with a tight timeout."""
    try:
        return subprocess.run(
            ["git", *args],
            cwd=cwd,
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None


def parse_status_paths(porcelain_output: str) -> list[str]:
    """Extract normalized relative paths from `git status --porcelain`."""
    paths: list[str] = []
    for line in porcelain_output.splitlines():
        if len(line) < 4:
            continue
        raw_path = line[3:].strip()
        if " -> " in raw_path:
            raw_path = raw_path.split(" -> ", 1)[1].strip()
        raw_path = raw_path.strip('"')
        if raw_path:
            paths.append(raw_path.replace("\\", "/"))
    return sorted(set(paths))


def is_forbidden_file(rel_path: str) -> bool:
    """Check whether a relative path is forbidden in the repository."""
    basename = os.path.basename(rel_path).lower()
    if basename == ".env.example":
        return False
    if basename in FORBIDDEN_BASENAMES:
        return True
    if basename == ".env" or basename.startswith(".env."):
        return True
    return basename.endswith(SENSITIVE_EXTENSIONS)


def is_test_path(rel_path: str) -> bool:
    """Skip secret regex checks in test files containing fake fixtures."""
    norm = rel_path.replace("\\", "/")
    return (
        norm.startswith("backend/tests/")
        or norm.startswith("tests/")
        or norm.startswith("frontend/test/")
        or norm.startswith(".agents/scripts/hooks/test_")
        or "/tests/" in norm
    )


def check_backend_layer_ast(repo_root: str, rel_path: str) -> list[str]:
    """Inspect a Python file in api/ or services/ using AST for forbidden imports/calls."""
    is_api = rel_path.startswith("backend/app/api/")
    is_service = rel_path.startswith("backend/app/services/")
    if not (is_api or is_service) or not rel_path.endswith(".py"):
        return []

    abs_path = Path(repo_root) / rel_path
    if not abs_path.is_file():
        return []

    try:
        source = abs_path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=rel_path)
    except (OSError, UnicodeDecodeError, SyntaxError):
        return []

    findings: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.name
                if name == "supabase" or name.startswith("supabase."):
                    findings.append(f"{rel_path}:{node.lineno} importa `{name}` directamente.")
                elif name == "app.core.supabase" or name.startswith("app.core.supabase."):
                    findings.append(f"{rel_path}:{node.lineno} importa `{name}` directamente.")
                elif is_api and (name == "app.repositories" or name.startswith("app.repositories.")):
                    findings.append(
                        f"{rel_path}:{node.lineno} importa `{name}` desde la capa API (debe usar services/)."
                    )
        elif isinstance(node, ast.ImportFrom):
            mod = node.module or ""
            imported_names = [a.name for a in node.names]
            if mod == "supabase" or mod.startswith("supabase."):
                findings.append(f"{rel_path}:{node.lineno} importa desde `{mod}` directamente.")
            elif mod == "app.core.supabase" or mod.startswith("app.core.supabase."):
                findings.append(f"{rel_path}:{node.lineno} importa desde `{mod}` directamente.")
            elif mod == "app.core" and "supabase" in imported_names:
                findings.append(f"{rel_path}:{node.lineno} importa `supabase` desde `app.core`.")
            elif is_api and (
                mod == "app.repositories"
                or mod.startswith("app.repositories.")
                or (mod == "app" and "repositories" in imported_names)
            ):
                findings.append(
                    f"{rel_path}:{node.lineno} importa repositorios desde la capa API (debe usar services/)."
                )
        elif isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id == "get_supabase_client":
                findings.append(f"{rel_path}:{node.lineno} invoca `get_supabase_client()` directamente.")
            elif isinstance(func, ast.Attribute) and func.attr == "get_supabase_client":
                findings.append(f"{rel_path}:{node.lineno} invoca `.get_supabase_client()` directamente.")
            elif isinstance(func, ast.Attribute) and func.attr == "table":
                findings.append(
                    f"{rel_path}:{node.lineno} invoca `.table(...)` fuera de `app/repositories/`."
                )

    return findings


def check_diff_secrets(diff_text: str) -> list[str]:
    """Scan added lines in unified diff for potential hardcoded secrets."""
    findings: list[str] = []
    current_file = ""
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            current_file = line[6:].strip().replace("\\", "/")
            continue
        if line.startswith("+++ "):
            current_file = ""
            continue
        if not line.startswith("+") or line.startswith("+++"):
            continue
        if current_file and is_test_path(current_file):
            continue
        added_content = line[1:]
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(added_content):
                target = current_file or "diff"
                findings.append(f"{target}: posible secreto hardcodeado detectado ({label}).")
                break
    return findings


def main() -> int:
    parser = argparse.ArgumentParser(description="ForgiaLab Stop/AfterAgent diff validator.")
    parser.add_argument(
        "--platform",
        choices=("antigravity", "gemini-cli"),
        required=True,
    )
    parsed = parser.parse_args()

    try:
        raw = sys.stdin.read().strip()
        data: dict[str, Any] = json.loads(raw) if raw else {}
        if not isinstance(data, dict):
            data = {}
    except (json.JSONDecodeError, ValueError):
        data = {}

    # Loop protection
    if parsed.platform == "antigravity":
        if data.get("continuationActive") is True:
            emit("allow")
            return 0
        termination = data.get("terminationReason")
        if termination and termination != "NO_TOOL_CALL":
            emit("allow")
            return 0
    else:
        if data.get("stop_hook_active") is True:
            emit("allow")
            return 0

    cwd = str(data.get("cwd") or os.getcwd())
    root_res = run_git(cwd, ["rev-parse", "--show-toplevel"])
    if root_res is None or root_res.returncode != 0:
        emit("allow")
        return 0
    repo_root = root_res.stdout.strip() or cwd

    status_res = run_git(repo_root, ["status", "--porcelain", "-uall"])
    if status_res is None or status_res.returncode != 0:
        emit("allow")
        return 0

    changed_paths = parse_status_paths(status_res.stdout)
    findings: list[str] = []

    for rel_path in changed_paths:
        if is_forbidden_file(rel_path):
            findings.append(f"Archivo prohibido en el working tree: `{rel_path}`.")
        findings.extend(check_backend_layer_ast(repo_root, rel_path))

    # Inspect both unstaged and staged diffs for hardcoded secrets
    for diff_args in (["diff", "--unified=0"], ["diff", "--cached", "--unified=0"]):
        diff_res = run_git(repo_root, diff_args)
        if diff_res and diff_res.returncode == 0 and diff_res.stdout:
            findings.extend(check_diff_secrets(diff_res.stdout))

    # Deduplicate while preserving order
    unique_findings = list(dict.fromkeys(findings))
    if not unique_findings:
        emit("allow")
        return 0

    summary = "Validación de cierre falló:\n- " + "\n- ".join(unique_findings)
    block_decision = "continue" if parsed.platform == "antigravity" else "deny"
    emit(block_decision, summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
