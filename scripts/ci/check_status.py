"""Fail a workflow step when a result JSON is not genuinely successful.

``PASS`` exits 0. ``BLOCKED`` exits 0 only with ``--allow-conditional-blocked``
and when every blocked capability is conditional (CARLA live, AI model weights,
AI closed loop); a blocked backend/frontend/evidence run stays a failure.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

CONDITIONAL = {"carla_live", "ai_model", "ai_closed_loop"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    parser.add_argument("--allow-conditional-blocked", action="store_true")
    args = parser.parse_args()
    payload = json.loads(Path(args.path).read_text(encoding="utf-8"))
    status = str(payload.get("overall_status") or payload.get("status") or "UNKNOWN").upper()
    blocked = set(payload.get("blocked_capabilities") or [])
    if status == "PASS":
        print(f"PASS: {args.path}")
        return 0
    if (
        status == "BLOCKED"
        and args.allow_conditional_blocked
        and blocked
        and blocked <= CONDITIONAL
    ):
        print(f"BLOCKED (conditional only): {sorted(blocked)}")
        return 0
    print(f"NOT ACCEPTABLE: status={status} blocked={sorted(blocked)}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
