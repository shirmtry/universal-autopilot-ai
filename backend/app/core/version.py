"""Application and source version metadata used by evidence and runs."""

from __future__ import annotations

import subprocess
from functools import lru_cache
from pathlib import Path

APP_VERSION = "0.2.0"
REPO_ROOT = Path(__file__).resolve().parents[3]


def _git(*args: str) -> str | None:
    try:
        result = subprocess.run(
            ["git", *args],
            cwd=str(REPO_ROOT),
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if result.returncode != 0:
        return None
    return result.stdout.strip() or None


@lru_cache(maxsize=1)
def source_version() -> dict:
    """Return app version plus best-effort git identity (never raises)."""
    status = _git("status", "--porcelain")
    return {
        "app_version": APP_VERSION,
        "git_commit": _git("rev-parse", "--short", "HEAD"),
        "git_branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "git_dirty": bool(status) if status is not None else None,
    }
