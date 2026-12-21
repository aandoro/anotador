#!/usr/bin/env python3
"""Lightweight PreToolUse / BeforeTool safety guardrail for ForgiaLab.

Reads hook JSON payload from stdin, always prints valid JSON to stdout,
and exits with code 0. Works for both Antigravity and Gemini CLI.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import sys
from typing import Any

SHELL_TOOLS = {"run_command", "run_shell_command"}
FILE_TOOLS = {
    "view_file",
    "write_to_file",
    "replace_file_content",
    "read_file",
    "write_file",
    "replace",
}
FILE_PATH_KEYS = ("TargetFile", "AbsolutePath", "file_path", "path")
SENSITIVE_EXTENSIONS = (".pem", ".key", ".pfx", ".keystore", ".jks")
ENV_READ_COMMANDS = {"cat", "head", "tail", "less", "more", "grep", "egrep", "fgrep", "sed", "awk"}


def emit(decision: str, reason: str | None = None) -> None:
    """Emit strict JSON output on stdout."""
    payload: dict[str, str] = {"decision": decision}
    if reason:
        payload["reason"] = reason
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")


def is_sensitive_path(raw_path: str) -> bool:
    """Return True if path points to a forbidden secret file (.env*, keys)."""
    cleaned = raw_path.strip().strip("\"'")
    if not cleaned:
        return False
    basename = os.path.basename(cleaned.rstrip("/\\")).lower()
    if basename == ".env.example":
        return False
    if basename == ".env" or basename.startswith(".env."):
        return True
    return basename.endswith(SENSITIVE_EXTENSIONS)


def split_shell_segments(command: str) -> list[str]:
    """Split a shell command string into coarse segments separated by ; && || |."""
    return [seg.strip() for seg in re.split(r"(?:&&|\|\||[;|\n])", command) if seg.strip()]


def check_shell_command(command: str) -> str | None:
    """Return a denial reason if command matches a blocked pattern, else None."""
    if not command or not command.strip():
        return None

    # 1. Secret exposure checks across whole command
    if re.search(r"\bgh\s+auth\s+token\b", command):
        return "Bloqueado: no se permite ejecutar `gh auth token` para evitar exponer credenciales."

    for segment in split_shell_segments(command):
        try:
            tokens = shlex.split(segment, posix=True)
        except ValueError:
            tokens = segment.split()

        if not tokens:
            continue

        # Strip leading VAR=val assignments
        idx = 0
        while idx < len(tokens) and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", tokens[idx]):
            idx += 1
        if idx >= len(tokens):
            continue

        args = tokens[idx:]
        exe = os.path.basename(args[0])

        # Git guardrails
        if exe == "git":
            sub_idx = 1
            while sub_idx < len(args) and args[sub_idx].startswith("-"):
                opt = args[sub_idx]
                sub_idx += 2 if opt in {"-C", "-c", "--git-dir", "--work-tree"} else 1
            if sub_idx < len(args):
                subcmd = args[sub_idx]
                subargs = args[sub_idx + 1 :]
                if subcmd == "push":
                    return "Bloqueado: `git push` está prohibido para los agentes; dejá los cambios en el working tree."
                if subcmd in {"checkout", "switch"}:
                    positional = [a for a in subargs if not a.startswith("-")]
                    if positional and positional[0] in {"main", "master"}:
                        return f"Bloqueado: no se permite cambiar a la rama `{positional[0]}` con `git {subcmd}`."
                if subcmd == "branch":
                    has_force_delete = "-D" in subargs
                    if has_force_delete and any(a in {"main", "master"} for a in subargs):
                        return "Bloqueado: no se permite borrar la rama `main`/`master`."
                if subcmd == "reset" and "--hard" in subargs:
                    return "Bloqueado: `git reset --hard` está prohibido para evitar pérdida de cambios."
                if subcmd == "clean":
                    short_flags = "".join(a[1:] for a in subargs if re.match(r"^-[A-Za-z]+$", a))
                    if "f" in short_flags and ("d" in short_flags or "x" in short_flags):
                        return "Bloqueado: `git clean -fd/-fx/-fdx` está prohibido para evitar pérdida de archivos."

        # Destructive rm -rf guardrail
        if exe == "rm":
            flags = [a for a in args[1:] if a.startswith("-") and a != "--"]
            short_flags = "".join(f[1:] for f in flags if not f.startswith("--"))
            has_r = "r" in short_flags or "R" in short_flags or "--recursive" in flags
            has_f = "f" in short_flags or "--force" in flags
            if has_r and has_f:
                targets = [a for a in args[1:] if not a.startswith("-")]
                dangerous_targets = {"/", "~", ".", "..", "*", ".git", "./.git", "$HOME"}
                for target in targets:
                    norm = target.rstrip("/") if target != "/" else "/"
                    if (
                        norm in dangerous_targets
                        or norm.endswith("/.git")
                        or target in {"/*", "~/*", ".*", "./*"}
                    ):
                        return f"Bloqueado: `rm -rf` sobre `{target}` es destructivo y no está permitido."

        # Reading .env files via shell utilities (allowing .env.example)
        if exe in ENV_READ_COMMANDS:
            for arg in args[1:]:
                if arg.startswith("-"):
                    continue
                if is_sensitive_path(arg):
                    return f"Bloqueado: no se permite leer el archivo sensible `{arg}` con `{exe}`."

    return None


def extract_tool_call(data: dict[str, Any], platform: str) -> tuple[str, dict[str, Any]]:
    """Extract (tool_name, tool_args) for Antigravity or Gemini CLI payload."""
    if platform == "antigravity":
        call = data.get("toolCall")
        if isinstance(call, dict):
            name = call.get("name") or ""
            args = call.get("args") or {}
            return str(name), args if isinstance(args, dict) else {}
        return "", {}

    name = data.get("tool_name") or ""
    args = data.get("tool_input") or {}
    return str(name), args if isinstance(args, dict) else {}


def main() -> int:
    parser = argparse.ArgumentParser(description="ForgiaLab PreToolUse/BeforeTool safety guard.")
    parser.add_argument(
        "--platform",
        choices=("antigravity", "gemini-cli"),
        required=True,
    )
    parsed = parser.parse_args()

    try:
        raw = sys.stdin.read().strip()
        if not raw:
            emit("allow")
            return 0
        data = json.loads(raw)
        if not isinstance(data, dict):
            emit("allow")
            return 0
    except (json.JSONDecodeError, ValueError):
        emit("allow")
        return 0

    tool_name, tool_args = extract_tool_call(data, parsed.platform)

    if tool_name in SHELL_TOOLS:
        cmd = tool_args.get("CommandLine") if parsed.platform == "antigravity" else tool_args.get("command")
        if cmd is None:
            cmd = tool_args.get("CommandLine") or tool_args.get("command") or ""
        reason = check_shell_command(str(cmd))
        if reason:
            emit("deny", reason)
            return 0

    if tool_name in FILE_TOOLS:
        for key in FILE_PATH_KEYS:
            value = tool_args.get(key)
            if isinstance(value, str) and is_sensitive_path(value):
                emit(
                    "deny",
                    f"Bloqueado: no se permite acceder ni modificar el archivo sensible `{value}`.",
                )
                return 0

    emit("allow")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
