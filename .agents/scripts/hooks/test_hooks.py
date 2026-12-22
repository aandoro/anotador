"""Unit tests for ForgiaLab lightweight hooks (guard_tool.py and check_diff.py)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

HOOKS_DIR = Path(__file__).resolve().parent
GUARD_SCRIPT = HOOKS_DIR / "guard_tool.py"
CHECK_DIFF_SCRIPT = HOOKS_DIR / "check_diff.py"


def run_hook(script: Path, platform: str, payload: dict) -> dict:
    proc = subprocess.run(
        [sys.executable, str(script), "--platform", platform],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    assert proc.stderr == "" or proc.stdout.strip().startswith("{")
    return json.loads(proc.stdout)


def init_temp_git_repo(tmp_path: Path) -> Path:
    subprocess.run(["git", "init", "-b", "feat/test"], cwd=tmp_path, check=True, capture_output=True)
    subprocess.run(["git", "config", "user.name", "Test"], cwd=tmp_path, check=True)
    subprocess.run(["git", "config", "user.email", "test@example.com"], cwd=tmp_path, check=True)
    readme = tmp_path / "README.md"
    readme.write_text("# Test\n", encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    subprocess.run(["git", "commit", "-m", "init"], cwd=tmp_path, check=True, capture_output=True)
    return tmp_path


@pytest.mark.parametrize("platform", ["antigravity", "gemini-cli"])
@pytest.mark.parametrize(
    "cmd",
    [
        "git push origin feat/issue-1",
        "git push --force-with-lease",
        "git checkout main",
        "git switch master",
        "git branch -D main",
        "git reset --hard HEAD",
        "git clean -fd",
        "git clean -fdx",
        "rm -rf /",
        "rm -rf .git",
        "gh auth token",
        "cat backend/.env",
    ],
)
def test_guard_tool_blocks_dangerous_commands(platform: str, cmd: str):
    if platform == "antigravity":
        payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
    else:
        payload = {"tool_name": "run_shell_command", "tool_input": {"command": cmd}}

    result = run_hook(GUARD_SCRIPT, platform, payload)
    assert result["decision"] == "deny"
    assert result.get("reason")


@pytest.mark.parametrize("platform", ["antigravity", "gemini-cli"])
@pytest.mark.parametrize(
    "cmd",
    [
        "git status",
        "python3 -m pytest -q",
        "flutter test",
        "cat backend/.env.example",
        "git checkout -b feat/issue-10",
    ],
)
def test_guard_tool_allows_safe_commands(platform: str, cmd: str):
    if platform == "antigravity":
        payload = {"toolCall": {"name": "run_command", "args": {"CommandLine": cmd}}}
    else:
        payload = {"tool_name": "run_shell_command", "tool_input": {"command": cmd}}

    result = run_hook(GUARD_SCRIPT, platform, payload)
    assert result["decision"] == "allow"


@pytest.mark.parametrize("platform", ["antigravity", "gemini-cli"])
@pytest.mark.parametrize("path", [".env", "backend/.env.production", "certs/server.pem", "id.key", "app.jks"])
def test_guard_tool_blocks_sensitive_files(platform: str, path: str):
    if platform == "antigravity":
        payload = {"toolCall": {"name": "view_file", "args": {"AbsolutePath": path}}}
    else:
        payload = {"tool_name": "read_file", "tool_input": {"file_path": path}}

    result = run_hook(GUARD_SCRIPT, platform, payload)
    assert result["decision"] == "deny"


@pytest.mark.parametrize("platform", ["antigravity", "gemini-cli"])
def test_guard_tool_allows_env_example(platform: str):
    if platform == "antigravity":
        payload = {"toolCall": {"name": "write_to_file", "args": {"TargetFile": "backend/.env.example"}}}
    else:
        payload = {"tool_name": "write_file", "tool_input": {"path": "backend/.env.example"}}

    result = run_hook(GUARD_SCRIPT, platform, payload)
    assert result["decision"] == "allow"


@pytest.mark.parametrize("platform", ["antigravity", "gemini-cli"])
def test_check_diff_clean_repo_allows(tmp_path: Path, platform: str):
    repo = init_temp_git_repo(tmp_path)
    payload = {"cwd": str(repo), "terminationReason": "NO_TOOL_CALL", "continuationActive": False}
    result = run_hook(CHECK_DIFF_SCRIPT, platform, payload)
    assert result["decision"] == "allow"


@pytest.mark.parametrize(
    ("platform", "expected_decision"),
    [("antigravity", "continue"), ("gemini-cli", "deny")],
)
@pytest.mark.parametrize("bad_file", ["agent_log.txt", "issue_body.md", ".env", "secret.pem"])
def test_check_diff_blocks_forbidden_files(
    tmp_path: Path, platform: str, expected_decision: str, bad_file: str
):
    repo = init_temp_git_repo(tmp_path)
    (repo / bad_file).write_text("oops\n", encoding="utf-8")
    payload = {"cwd": str(repo), "terminationReason": "NO_TOOL_CALL", "continuationActive": False}
    result = run_hook(CHECK_DIFF_SCRIPT, platform, payload)
    assert result["decision"] == expected_decision
    assert bad_file in result["reason"]


@pytest.mark.parametrize(
    ("platform", "expected_decision"),
    [("antigravity", "continue"), ("gemini-cli", "deny")],
)
def test_check_diff_blocks_api_and_service_layer_violations(
    tmp_path: Path, platform: str, expected_decision: str
):
    repo = init_temp_git_repo(tmp_path)
    api_file = repo / "backend/app/api/v1/endpoints/bad_api.py"
    api_file.parent.mkdir(parents=True)
    api_file.write_text("from app.repositories.user_repository import UserRepository\n", encoding="utf-8")

    svc_file = repo / "backend/app/services/bad_service.py"
    svc_file.parent.mkdir(parents=True)
    svc_file.write_text("from app.core.supabase import get_supabase_client\n", encoding="utf-8")

    payload = {"cwd": str(repo), "terminationReason": "NO_TOOL_CALL", "continuationActive": False}
    result = run_hook(CHECK_DIFF_SCRIPT, platform, payload)
    assert result["decision"] == expected_decision
    assert "bad_api.py" in result["reason"]
    assert "bad_service.py" in result["reason"]


@pytest.mark.parametrize("platform", ["antigravity", "gemini-cli"])
def test_check_diff_ignores_comments_and_docstrings(tmp_path: Path, platform: str):
    repo = init_temp_git_repo(tmp_path)
    svc_file = repo / "backend/app/services/clean_service.py"
    svc_file.parent.mkdir(parents=True)
    svc_file.write_text(
        '"""PROHIBIDO interactuar directamente con supabase o .table()."""\n'
        "# from app.core.supabase import get_supabase_client\n"
        "class CleanService:\n"
        "    pass\n",
        encoding="utf-8",
    )
    payload = {"cwd": str(repo), "terminationReason": "NO_TOOL_CALL", "continuationActive": False}
    result = run_hook(CHECK_DIFF_SCRIPT, platform, payload)
    assert result["decision"] == "allow"


@pytest.mark.parametrize(
    ("platform", "expected_decision"),
    [("antigravity", "continue"), ("gemini-cli", "deny")],
)
def test_check_diff_blocks_hardcoded_secret_in_diff(
    tmp_path: Path, platform: str, expected_decision: str
):
    repo = init_temp_git_repo(tmp_path)
    app_file = repo / "backend/app/core/leak.py"
    app_file.parent.mkdir(parents=True)
    fake_google_key = "AIzaSy" + ("A1b2C3d4E5" * 3)
    app_file.write_text(f'KEY = "{fake_google_key}"\n', encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=repo, check=True)

    payload = {"cwd": str(repo), "terminationReason": "NO_TOOL_CALL", "continuationActive": False}
    result = run_hook(CHECK_DIFF_SCRIPT, platform, payload)
    assert result["decision"] == expected_decision
    assert "secreto" in result["reason"].lower()


def test_check_diff_loop_protection(tmp_path: Path):
    repo = init_temp_git_repo(tmp_path)
    (repo / "agent_log.txt").write_text("bad\n", encoding="utf-8")

    ag_result = run_hook(
        CHECK_DIFF_SCRIPT,
        "antigravity",
        {"cwd": str(repo), "terminationReason": "NO_TOOL_CALL", "continuationActive": True},
    )
    assert ag_result["decision"] == "allow"

    ag_err_result = run_hook(
        CHECK_DIFF_SCRIPT,
        "antigravity",
        {"cwd": str(repo), "terminationReason": "ERROR", "continuationActive": False},
    )
    assert ag_err_result["decision"] == "allow"

    gc_result = run_hook(
        CHECK_DIFF_SCRIPT,
        "gemini-cli",
        {"cwd": str(repo), "stop_hook_active": True},
    )
    assert gc_result["decision"] == "allow"


def test_pace_free_tier_spacing(tmp_path: Path):
    import time

    pacer_script = HOOKS_DIR / "pace_free_tier.py"
    state_file = tmp_path / "gemini_last_req_ts"
    cmd = [
        sys.executable,
        str(pacer_script),
        "--interval",
        "0.25",
        "--state-file",
        str(state_file),
    ]

    # 1st call returns immediately (no prior timestamp)
    t0 = time.monotonic()
    p1 = subprocess.run(cmd, input="{}", capture_output=True, text=True, timeout=5, check=True)
    d1 = time.monotonic() - t0
    assert json.loads(p1.stdout) == {}
    assert d1 < 0.15

    # 2nd immediate call sleeps to honor interval
    t1 = time.monotonic()
    p2 = subprocess.run(cmd, input="{}", capture_output=True, text=True, timeout=5, check=True)
    d2 = time.monotonic() - t1
    assert json.loads(p2.stdout) == {}
    assert d2 >= 0.18

    # 3rd call after sleeping past interval returns immediately
    time.sleep(0.26)
    t2 = time.monotonic()
    p3 = subprocess.run(cmd, input="{}", capture_output=True, text=True, timeout=5, check=True)
    d3 = time.monotonic() - t2
    assert json.loads(p3.stdout) == {}
    assert d3 < 0.15

