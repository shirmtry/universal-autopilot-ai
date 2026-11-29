"""Least-privilege secret scan for the overnight pipeline.

Scans tracked and untracked (not ignored) repository files for credential
patterns and tracked ``.env``/key files. Matches are redacted before they reach
logs or the JSON report; the scanner never prints a full secret.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from scripts.ci.common import utc_now, write_json  # noqa: E402

MAX_BYTES = 2 * 1024 * 1024
SKIP_DIRS = {".git", "node_modules", "dist", ".venv", "__pycache__", "playwright-report"}
SKIP_SUFFIXES = {
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
    ".ico",
    ".pdf",
    ".zip",
    ".npz",
    ".ply",
    ".woff",
    ".woff2",
    ".ttf",
    ".pyc",
}
RULES = (
    (
        "private_key",
        re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA )?PRIVATE KEY-----"),
    ),
    ("github_token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{20,}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z\-_]{35}\b")),
    (
        "assigned_secret",
        re.compile(
            r"(?i)\b(?:api[_-]?key|client[_-]?secret|access[_-]?token|password)\b"
            r"\s*[:=]\s*[\"'][A-Za-z0-9._\-/+]{16,}[\"']"
        ),
    ),
)


def _tracked_files() -> list[Path]:
    try:
        output = subprocess.run(
            ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
            cwd=REPO_ROOT,
            capture_output=True,
            check=True,
        ).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.CalledProcessError):
        return sorted(path for path in REPO_ROOT.rglob("*") if path.is_file())
    paths = []
    for raw in output.split("\0"):
        if raw:
            path = REPO_ROOT / raw
            if path.is_file():
                paths.append(path)
    return paths


def _skip(path: Path, relative: str) -> bool:
    if any(part in SKIP_DIRS for part in Path(relative).parts):
        return True
    if path.suffix.lower() in SKIP_SUFFIXES:
        return True
    try:
        return path.stat().st_size > MAX_BYTES
    except OSError:
        return True


def _sensitive_file(relative: str) -> str | None:
    name = Path(relative).name
    if name == ".env" or (name.startswith(".env.") and name != ".env.example"):
        return "env_file_tracked"
    if name in ("id_rsa", "id_dsa", "id_ecdsa", "id_ed25519") or name.endswith(".pem"):
        return "private_key_file_tracked"
    return None


def _redact(value: str) -> str:
    value = value.strip()
    return f"{value[:4]}***" if len(value) > 4 else "***"


def scan() -> dict:
    findings: list[dict] = []
    scanned = 0
    skipped = 0
    for path in _tracked_files():
        try:
            relative = path.relative_to(REPO_ROOT).as_posix()
        except ValueError:
            relative = path.as_posix()
        rule = _sensitive_file(relative)
        if rule:
            findings.append({"path": relative, "line": 0, "rule": rule, "match": "***"})
        if _skip(path, relative):
            skipped += 1
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            skipped += 1
            continue
        scanned += 1
        for line_number, line in enumerate(text.splitlines(), start=1):
            for rule_name, pattern in RULES:
                match = pattern.search(line)
                if match:
                    findings.append(
                        {
                            "path": relative,
                            "line": line_number,
                            "rule": rule_name,
                            "match": _redact(match.group(0)),
                        }
                    )
    return {
        "kind": "security",
        "status": "PASS" if not findings else "FAIL",
        "generated_at": utc_now(),
        "files_scanned": scanned,
        "files_skipped": skipped,
        "findings": findings,
        "notes": [
            "Matches are redacted; full values are never written to logs or reports.",
            "Only repository files that are tracked or untracked-but-not-ignored are scanned.",
        ],
        "simulation_only": True,
        "real_vehicle_control": False,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", default="reports/overnight/secret-scan.json")
    parser.add_argument("--print", action="store_true", dest="echo")
    args = parser.parse_args()
    payload = scan()
    write_json(args.out, payload)
    if args.echo:
        print(
            json.dumps(
                {
                    "status": payload["status"],
                    "files_scanned": payload["files_scanned"],
                    "findings": payload["findings"],
                },
                indent=2,
            )
        )
    return 0 if payload["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
