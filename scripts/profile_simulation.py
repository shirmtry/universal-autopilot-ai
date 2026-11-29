"""Profile the deterministic local simulation closed loop.

This is a local sizing aid, not a hardware benchmark. It measures the full
runtime (simulation + perception + prediction + planning + control + safety +
evaluation) without real-time pacing, so results never depend on wall-clock
sleeps.

Usage:
    python scripts/profile_simulation.py --scenario scn_highway --repeat 5
    python scripts/profile_simulation.py --json reports/profile.json
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from backend.app.models.registry import DEFAULT_RUN_MODEL  # noqa: E402
from backend.app.simulator.runtime import Overrides, runtime_from_ids  # noqa: E402
from simulation.local_simulator.scenarios import list_scenarios, load_scenario  # noqa: E402


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--scenario", default="scn_highway", help="scenario id to profile")
    parser.add_argument("--profile", default=None, help="vehicle profile id override")
    parser.add_argument("--model", default=DEFAULT_RUN_MODEL, help="model id")
    parser.add_argument("--seed", type=int, default=None, help="seed override")
    parser.add_argument("--time-limit", type=float, default=None, help="simulated seconds cap")
    parser.add_argument("--dt", type=float, default=None, help="timestep override (seconds)")
    parser.add_argument("--repeat", type=int, default=3, help="number of repeats")
    parser.add_argument("--json", default=None, help="optional path to write JSON results")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    scenario = load_scenario(args.scenario)
    available = [item["scenario_id"] for item in list_scenarios()]
    if args.scenario not in available:
        print(f"unknown scenario '{args.scenario}'; choose from: {', '.join(available)}")
        return 2
    profile_id = args.profile or scenario["vehicle_profile"]

    samples: list[dict] = []
    for index in range(max(1, args.repeat)):
        overrides = Overrides(
            seed=args.seed,
            time_limit=args.time_limit,
            dt=args.dt,
        )
        runtime = runtime_from_ids(
            scenario=scenario,
            profile_id=profile_id,
            model_id=args.model,
            overrides=overrides,
        )
        runtime.set_ids(f"profile_{index}", None)
        started = time.perf_counter()
        summary = runtime.run_to_completion()
        wall = time.perf_counter() - started
        ticks = int(summary["ticks"])
        dt_s = float(summary["simulation_config"]["dt_s"])
        sim_time = dt_s * ticks
        samples.append(
            {
                "repeat": index,
                "ticks": ticks,
                "dt_s": dt_s,
                "sim_seconds": round(sim_time, 4),
                "wall_seconds": round(wall, 5),
                "ticks_per_second": round(ticks / wall, 2) if wall > 0 else 0.0,
                "realtime_factor": round(sim_time / wall, 2) if wall > 0 else 0.0,
                "ms_per_tick": round(1000 * wall / ticks, 4) if ticks else 0.0,
                "outcome": summary["outcome"],
                "telemetry_hash": summary["reproducibility"]["telemetry_hash"],
            }
        )

    wall_samples = [item["wall_seconds"] for item in samples]
    result = {
        "scenario_id": args.scenario,
        "profile_id": profile_id,
        "model_id": args.model,
        "dt_s": samples[0]["dt_s"],
        "repeats": len(samples),
        "median_wall_seconds": round(statistics.median(wall_samples), 5),
        "best_wall_seconds": round(min(wall_samples), 5),
        "median_ticks_per_second": round(
            statistics.median(item["ticks_per_second"] for item in samples), 2
        ),
        "median_realtime_factor": round(
            statistics.median(item["realtime_factor"] for item in samples), 2
        ),
        "simulation_only": True,
        "note": "Local sizing aid. Not a hardware benchmark or real-world latency claim.",
        "samples": samples,
    }

    print(json.dumps({k: v for k, v in result.items() if k != "samples"}, indent=2))
    print(f"repeats: {len(samples)} (per-repeat details in JSON output)")
    if args.json:
        path = Path(args.json)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(result, indent=2), encoding="utf-8")
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
