"""Planning-side trajectory validation and prediction accuracy metrics (V3).

These helpers upgrade the V2 pipeline in place: the planner emits candidate
trajectories, the validator rejects infeasible or stale ones *before* execution,
and prediction accuracy is measured with ADE/FDE for evaluation only.
"""

from __future__ import annotations

import math

Point = tuple[float, float]


def _normalise(trajectory: list) -> list[Point]:
    points: list[Point] = []
    for item in trajectory:
        if isinstance(item, dict):
            points.append((float(item["x"]), float(item["y"])))
        elif isinstance(item, (tuple, list)) and len(item) >= 2:
            points.append((float(item[0]), float(item[1])))
        else:
            raise ValueError(f"unsupported trajectory point: {item!r}")
    return points


def validate_trajectory(
    trajectory: list,
    *,
    dt: float,
    max_speed_mps: float,
    max_step_m: float | None = None,
    max_heading_change_rad: float = 1.2,
) -> dict:
    """Reject empty, non-finite, discontinuous or over-speed trajectories."""
    issues: list[dict] = []
    try:
        points = _normalise(trajectory)
    except (KeyError, TypeError, ValueError) as exc:
        return {
            "valid": False,
            "issues": [{"rule": "malformed", "detail": str(exc)}],
            "point_count": 0,
        }
    if not points:
        return {"valid": False, "issues": [{"rule": "empty_trajectory"}], "point_count": 0}
    for index, (x, y) in enumerate(points):
        if not (math.isfinite(x) and math.isfinite(y)):
            issues.append({"rule": "non_finite", "index": index})
    if len(points) > 1 and dt <= 0:
        issues.append({"rule": "invalid_dt", "dt": dt})

    step_limit = max_step_m if max_step_m is not None else max_speed_mps * dt * 1.5
    prev_heading: float | None = None
    for index in range(1, len(points)):
        x0, y0 = points[index - 1]
        x1, y1 = points[index]
        step = math.hypot(x1 - x0, y1 - y0)
        if step > step_limit:
            issues.append({"rule": "discontinuity", "index": index, "step_m": round(step, 3)})
        speed = step / dt if dt > 0 else math.inf
        if speed > max_speed_mps * 1.05:
            issues.append({"rule": "overspeed", "index": index, "speed_mps": round(speed, 3)})
        if step > 1e-6:
            heading = math.atan2(y1 - y0, x1 - x0)
            if prev_heading is not None:
                delta = abs(
                    math.atan2(math.sin(heading - prev_heading), math.cos(heading - prev_heading))
                )
                if delta > max_heading_change_rad:
                    issues.append(
                        {"rule": "heading_jump", "index": index, "delta_rad": round(delta, 3)}
                    )
            prev_heading = heading
    return {"valid": not issues, "issues": issues, "point_count": len(points)}


def ade_fde(predicted: list[Point], truth: list[Point]) -> dict:
    """Average/Final Displacement Error over a shared horizon."""
    horizon = min(len(predicted), len(truth))
    if horizon == 0:
        return {"ade": None, "fde": None, "horizon": 0}
    errors = [
        math.hypot(predicted[i][0] - truth[i][0], predicted[i][1] - truth[i][1])
        for i in range(horizon)
    ]
    return {
        "ade": round(sum(errors) / horizon, 3),
        "fde": round(errors[-1], 3),
        "horizon": horizon,
    }


def prediction_summary(
    predicted: list[Point],
    truth: list[Point] | None = None,
    *,
    confidence: float | None = None,
    uncertainty_m: float | None = None,
) -> dict:
    result = {
        "horizon": min(len(predicted), len(truth) if truth else len(predicted)),
        "confidence": confidence,
        "uncertainty_m": uncertainty_m,
        "ground_truth_compared": truth is not None,
    }
    if truth is not None:
        result.update(ade_fde(predicted, truth))
    return result
