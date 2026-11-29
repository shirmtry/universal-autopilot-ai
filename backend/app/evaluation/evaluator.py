"""Independent run evaluator that computes metrics and scenario success checks."""

from __future__ import annotations

from backend.app.evaluation.metrics import DEFINITIONS, metric_detail

BOOLEAN_METRICS = {"scenario_success", "reproducibility_verified"}


class RunEvaluator:
    def __init__(
        self,
        *,
        scenario: dict,
        profile_id: str,
        model_id: str,
        perception_mode: str,
        route_length: float,
        seed: int,
    ):
        self.scenario = scenario
        self.profile_id = profile_id
        self.model_id = model_id
        self.perception_mode = perception_mode
        self.route_length = route_length
        self.seed = seed
        self.expected = scenario["expected_safety_properties"]
        self.reset()

    def reset(self) -> None:
        self.ticks = 0
        self.sensor_ok_ticks = 0
        self.speed_sum = 0.0
        self.max_speed = 0.0
        self.latencies: list[float] = []
        self.collisions = 0
        self.lane_violations = 0
        self.red_light_violations = 0
        self.signals_crossed = 0
        self.emergency_stops = 0
        self.unsafe_keys: set[tuple[str, int]] = set()
        self.warnings: list[dict] = []
        self.safety_event_count = 0
        self.final_completion = 0.0
        self.final_sim_time = 0.0
        self.final_distance = 0.0
        self.timeout = False
        self.telemetry_hash: str | None = None
        self.reproducibility_verified: bool | None = None

    def observe(
        self, *, snapshot: dict, safety_result: dict, prediction: dict, latency_ms: float
    ) -> None:
        self.ticks += 1
        ego = snapshot["ego"]
        self.speed_sum += float(ego["speed_mps"])
        self.max_speed = max(self.max_speed, float(ego["speed_mps"]))
        self.latencies.append(latency_ms)
        self.final_completion = float(ego["route_completion_pct"])
        self.final_sim_time = float(snapshot["sim_time"])
        self.final_distance = float(ego["distance_m"])
        enabled = [
            s
            for s, info in snapshot.get("sensor_health", {}).items()
            if info.get("enabled") and s in ("camera", "lidar")
        ]
        if enabled and all(snapshot["sensor_health"][s]["healthy"] for s in enabled):
            self.sensor_ok_ticks += 1
        if safety_result.get("new_emergency"):
            self.emergency_stops += 1
        if safety_result.get("timeout"):
            self.timeout = True
        for event in safety_result.get("events", []):
            self.safety_event_count += 1
            rule = event["rule"]
            if rule == "collision":
                self.collisions += 1
            elif rule == "lane_boundary_violation":
                self.lane_violations += 1
            elif rule == "red_light_violation":
                self.red_light_violations += 1
            elif rule == "signal_crossed":
                self.signals_crossed += 1
            elif event["severity"] == "warning" and len(self.warnings) < 30:
                self.warnings.append({"t": event["t"], "rule": rule, "message": event["message"]})
        for conflict in prediction.get("conflicts", []):
            if conflict.get("risk", 0) >= 0.6:
                key = (conflict["track_id"], int(snapshot["sim_time"]))
                self.unsafe_keys.add(key)

    def set_telemetry_hash(self, value: str) -> None:
        self.telemetry_hash = value

    def set_reproducibility(self, value: bool) -> None:
        self.reproducibility_verified = value

    def _p95(self) -> float | None:
        if len(self.latencies) < 5:
            return None
        ordered = sorted(self.latencies)
        index = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
        return ordered[index]

    def metrics(self) -> dict[str, float | None]:
        duration = self.final_sim_time
        distance_km = self.final_distance / 1000.0
        avg_speed = 3.6 * self.final_distance / duration if duration > 0 else None
        compliance = None
        if self.signals_crossed > 0:
            compliance = round(
                100.0 * (self.signals_crossed - self.red_light_violations) / self.signals_crossed, 2
            )
        latency_mean = sum(self.latencies) / len(self.latencies) if self.latencies else None
        return {
            "route_completion_pct": round(self.final_completion, 2),
            "collision_count": float(self.collisions),
            "collision_rate_per_km": round(self.collisions / max(distance_km, 0.001), 3),
            "lane_violation_count": float(self.lane_violations),
            "lane_violation_rate_per_km": round(self.lane_violations / max(distance_km, 0.001), 3),
            "traffic_rule_compliance_pct": compliance,
            "red_light_violation_count": float(self.red_light_violations),
            "unsafe_interaction_events": float(len(self.unsafe_keys)),
            "emergency_stop_events": float(self.emergency_stops),
            "average_speed_kmh": round(avg_speed, 2) if avg_speed is not None else None,
            "simulation_duration_s": round(duration, 2),
            "inference_latency_ms": round(latency_mean, 3) if latency_mean is not None else None,
            "inference_latency_p95_ms": (
                round(self._p95(), 3) if self._p95() is not None else None
            ),
            "scenario_success": None,
            "sensor_availability_pct": round(100.0 * self.sensor_ok_ticks / max(self.ticks, 1), 2),
            "reproducibility_verified": (
                1.0
                if self.reproducibility_verified
                else (0.0 if self.reproducibility_verified is False else None)
            ),
        }

    def checks(self, metrics: dict) -> list[dict]:
        expected = self.expected
        items = [
            ("max_collisions", "collision_count", "max"),
            ("max_lane_violations", "lane_violation_count", "max"),
            ("min_route_completion_pct", "route_completion_pct", "min"),
            ("max_red_light_violations", "red_light_violation_count", "max"),
            ("max_emergency_stops", "emergency_stop_events", "max"),
            ("max_unsafe_interactions", "unsafe_interaction_events", "max"),
            ("min_emergency_stops", "emergency_stop_events", "min"),
        ]
        checks = []
        for expected_key, metric_name, mode in items:
            if expected_key not in expected:
                continue
            required = expected[expected_key]
            actual = metrics.get(metric_name)
            if actual is None:
                passed = False
            elif mode == "max":
                passed = actual <= required
            else:
                passed = actual >= required
            checks.append(
                {
                    "property": expected_key,
                    "metric": metric_name,
                    "mode": mode,
                    "required": required,
                    "actual": actual,
                    "pass": bool(passed),
                }
            )
        return checks

    def finalize(self) -> dict:
        metrics = self.metrics()
        checks = self.checks(metrics)
        success = all(check["pass"] for check in checks) and bool(checks)
        metrics["scenario_success"] = 1.0 if success else 0.0
        details = []
        for definition in DEFINITIONS:
            value = metrics.get(definition.name)
            detail = metric_detail(definition.name, value)
            details.append(detail)
        return {
            "scenario_id": self.scenario["scenario_id"],
            "scenario_name": self.scenario["scenario_name"],
            "profile_id": self.profile_id,
            "model_id": self.model_id,
            "perception_mode": self.perception_mode,
            "seed": self.seed,
            "route_length_m": round(self.route_length, 2),
            "expected_safety_properties": self.expected,
            "metrics": metrics,
            "metric_definitions": details,
            "checks": checks,
            "success": success,
            "outcome": "pass" if success else "fail",
            "warnings": self.warnings,
            "safety_event_count": self.safety_event_count,
            "ticks": self.ticks,
            "timeout": self.timeout,
            "reproducibility": {
                "seed": self.seed,
                "telemetry_hash": self.telemetry_hash,
                "verified": self.reproducibility_verified,
                "method": "SHA-256 over canonical telemetry series",
            },
        }
