"""Metric definitions. Every metric states formula, unit, period, source and validity."""

from __future__ import annotations

from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class MetricDefinition:
    name: str
    label: str
    formula: str
    unit: str
    period: str
    source: str
    validity: str

    def to_dict(self) -> dict:
        return asdict(self)


DEFINITIONS = (
    MetricDefinition(
        "route_completion_pct",
        "Route completion",
        "100 * final_route_progress_m / route_length_m",
        "%",
        "end of run",
        "simulator route projection",
        "requires route_length_m > 0; value clamped to [0, 100]",
    ),
    MetricDefinition(
        "collision_count",
        "Collisions",
        "count of distinct independent collision events (2 s de-duplication per actor)",
        "count",
        "whole run",
        "independent SafetyMonitor oriented-bounding-box checks",
        "requires ego and actor dimensions in the configured vehicle profile",
    ),
    MetricDefinition(
        "collision_rate_per_km",
        "Collision rate",
        "collision_count / max(distance_travelled_km, 0.001)",
        "collisions/km",
        "whole run",
        "SafetyMonitor + simulator odometry",
        "requires distance_travelled_km > 0",
    ),
    MetricDefinition(
        "lane_violation_count",
        "Lane boundary violations",
        "count of lane boundary events (1 s de-duplication)",
        "count",
        "whole run",
        "SafetyMonitor lane geometry checks",
        "requires lane width and ego width; lane centreline offset is measured at 10 Hz",
    ),
    MetricDefinition(
        "lane_violation_rate_per_km",
        "Lane violation rate",
        "lane_violation_count / max(distance_travelled_km, 0.001)",
        "violations/km",
        "whole run",
        "SafetyMonitor + simulator odometry",
        "requires distance_travelled_km > 0",
    ),
    MetricDefinition(
        "traffic_rule_compliance_pct",
        "Traffic-signal compliance",
        "100 * (signalised_crossings - red_light_violations) / signalised_crossings",
        "%",
        "whole run",
        "simulator signal phases + SafetyMonitor crossing detection",
        "requires at least one signalised stop-line crossing; otherwise value is null",
    ),
    MetricDefinition(
        "red_light_violation_count",
        "Red-light violations",
        "count of red-light stop-line crossings",
        "count",
        "whole run",
        "SafetyMonitor crossing detection",
        "requires a signalised route lane",
    ),
    MetricDefinition(
        "unsafe_interaction_events",
        "Unsafe interaction events",
        "distinct predicted conflicts with conflict risk >= 0.6 (1 s de-duplication per track)",
        "count",
        "whole run",
        "TrajectoryPredictor constant-velocity conflict scoring",
        "requires perception tracks; prediction uncertainty grows with horizon and reduced visibility",
    ),
    MetricDefinition(
        "emergency_stop_events",
        "Emergency stop events",
        "count of rising edges of the independent emergency-stop request",
        "count",
        "whole run",
        "SafetyMonitor",
        "requires safety monitor enabled and simulator state available",
    ),
    MetricDefinition(
        "average_speed_kmh",
        "Average simulated speed",
        "3.6 * distance_travelled_m / simulation_duration_s",
        "km/h",
        "whole run",
        "simulator odometry",
        "requires simulation_duration_s > 0",
    ),
    MetricDefinition(
        "simulation_duration_s",
        "Simulation duration",
        "final simulator time",
        "s",
        "end of run",
        "simulator clock",
        "always valid for completed runs",
    ),
    MetricDefinition(
        "inference_latency_ms",
        "Mean AI inference latency",
        "mean wall-clock duration of one perception+prediction+planning+control step",
        "ms",
        "whole run",
        "runtime stopwatch around the AI pipeline",
        "excludes database writes and network I/O; wall-clock values are not reproducible across machines",
    ),
    MetricDefinition(
        "inference_latency_p95_ms",
        "P95 AI inference latency",
        "95th percentile wall-clock duration of one AI pipeline step",
        "ms",
        "whole run",
        "runtime stopwatch around the AI pipeline",
        "requires at least 20 measured steps for a stable percentile",
    ),
    MetricDefinition(
        "scenario_success",
        "Scenario success",
        "1 if every configured expected_safety_properties check passes, else 0",
        "boolean",
        "end of run",
        "evaluation engine",
        "success is evaluated against configured requirements, not merely run completion",
    ),
    MetricDefinition(
        "sensor_availability_pct",
        "Sensor availability",
        "100 * ticks_with_enabled_sensors_healthy / total_ticks",
        "%",
        "whole run",
        "simulator sensor-health model",
        "counts only sensors enabled in the scenario configuration",
    ),
    MetricDefinition(
        "reproducibility_verified",
        "Reproducibility",
        "1 if a repeat run with the same seed produced an identical telemetry hash",
        "boolean",
        "on verification",
        "telemetry SHA-256 comparison",
        "requires /api/runs/{id}/verify-reproducibility; false until verified",
    ),
)

DEFINITION_MAP = {d.name: d for d in DEFINITIONS}


def metric_detail(name: str, value) -> dict:
    definition = DEFINITION_MAP[name]
    out = definition.to_dict()
    out["value"] = value
    return out
