#!/usr/bin/env python3
"""Lightweight BeforeModel pacer for Gemini API Free Tier in CI.

Ensures a minimum interval between consecutive model calls so that
requests stay below 5 RPM and spread token usage below 250k TPM.
The first call for a given state file returns immediately (0s delay),
so models with 404 or limit: 0 fail fast.

Always outputs `{}` to stdout and exits 0 (strict Gemini CLI hook contract).
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path


def read_last_ts(state_path: Path) -> float | None:
    """Return the last monotonic timestamp stored in state_path, or None."""
    try:
        raw = state_path.read_text(encoding="utf-8").strip()
        if not raw:
            return None
        return float(raw)
    except (OSError, ValueError):
        return None


def write_last_ts(state_path: Path, ts: float) -> None:
    """Persist the latest monotonic timestamp atomically when possible."""
    try:
        state_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = state_path.with_name(f"{state_path.name}.{os.getpid()}.tmp")
        tmp_path.write_text(f"{ts:.6f}\n", encoding="utf-8")
        os.replace(tmp_path, state_path)
    except OSError:
        try:
            state_path.write_text(f"{ts:.6f}\n", encoding="utf-8")
        except OSError:
            pass


def main() -> int:
    parser = argparse.ArgumentParser(description="CI Free Tier BeforeModel request pacer.")
    parser.add_argument(
        "--interval",
        type=float,
        default=13.0,
        help="Minimum seconds between consecutive model requests.",
    )
    parser.add_argument(
        "--state-file",
        type=str,
        default="/tmp/gemini_last_req_ts",
        help="File storing the last request monotonic timestamp.",
    )
    args = parser.parse_args()

    # Drain stdin safely without failing if empty or malformed
    try:
        sys.stdin.read()
    except Exception:
        pass

    interval = max(0.0, float(args.interval))
    state_path = Path(args.state_file)
    now = time.monotonic()
    last_ts = read_last_ts(state_path)

    if last_ts is not None and now >= last_ts:
        elapsed = now - last_ts
        if elapsed < interval:
            time.sleep(interval - elapsed)

    write_last_ts(state_path, time.monotonic())
    sys.stdout.write("{}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
