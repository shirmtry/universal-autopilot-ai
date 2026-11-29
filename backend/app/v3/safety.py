"""Independent simulation safety monitor (V3).

The monitor is deliberately decoupled from the AI planner: it consumes health and
state reports and can latch an emergency stop on its own. It only ever stops a
*virtual* controller; there is no path to a real vehicle.
"""

from __future__ import annotations

from enum import StrEnum

CRITICAL = "critical"
WARNING = "warning"
INFO = "info"


class SafetySeverity(StrEnum):
    INFO = "info"
    WARNING = "warning"
    CRITICAL = "critical"


def _event(
    rule: str,
    severity: SafetySeverity,
    message: str,
    source: str,
    required_response: str,
    observed_response: str,
    data: dict | None = None,
) -> dict:
    return {
        "rule": rule,
        "severity": severity.value,
        "message": message,
        "source": source,
        "required_response": required_response,
        "observed_response": observed_response,
        "data": data or {},
    }


class SafetyMonitorV3:
    def __init__(
        self,
        *,
        max_telemetry_gap_s: float = 1.0,
        controller_timeout_s: float = 0.5,
        prediction_uncertainty_limit_m: float = 3.0,
    ):
        self.max_telemetry_gap_s = max_telemetry_gap_s
        self.controller_timeout_s = controller_timeout_s
        self.prediction_uncertainty_limit_m = prediction_uncertainty_limit_m
        self.emergency_active = False
        self.latched_reason: str | None = None
        self.history: list[dict] = []

    def reset(self) -> None:
        self.emergency_active = False
        self.latched_reason = None
        self.history.clear()

    def evaluate(
        self,
        *,
        sensor_health: dict | None = None,
        sync_state: str | None = None,
        telemetry_gap_s: float = 0.0,
        controller_last_seen_s: float | None = None,
        sim_connected: bool = True,
        collisions: int = 0,
        lane_violation: bool = False,
        prediction_uncertainty_m: float | None = None,
        pre_execution_valid: bool = True,
    ) -> dict:
        events: list[dict] = []
        health = sensor_health or {}
        healthy_sensors = [name for name, entry in health.items() if entry.get("healthy", True)]
        unhealthy = [name for name, entry in health.items() if not entry.get("healthy", True)]
        if unhealthy and not healthy_sensors:
            events.append(
                _event(
                    "sensor_blackout",
                    SafetySeverity.CRITICAL,
                    "All configured sensors are unhealthy.",
                    "sensor_health",
                    "Emergency simulation stop.",
                    "Stop requested.",
                    {"unhealthy": unhealthy},
                )
            )
        elif unhealthy:
            events.append(
                _event(
                    "sensor_degraded",
                    SafetySeverity.WARNING,
                    f"Sensors unhealthy: {', '.join(unhealthy)}.",
                    "sensor_health",
                    "Reduce speed, continue with remaining sensors.",
                    "Degraded operation reported.",
                    {"unhealthy": unhealthy},
                )
            )

        if sync_state and sync_state not in ("synced", "single_sensor", "pending", "ok"):
            severity = (
                SafetySeverity.CRITICAL
                if sync_state in ("disconnected",)
                else SafetySeverity.WARNING
            )
            events.append(
                _event(
                    "sensor_synchronization",
                    severity,
                    f"Sensor synchronization state is '{sync_state}'.",
                    "sensor_sync",
                    "Reject unsynchronized frames.",
                    "Frames rejected.",
                    {"state": sync_state},
                )
            )

        if telemetry_gap_s > self.max_telemetry_gap_s:
            events.append(
                _event(
                    "telemetry_gap",
                    SafetySeverity.CRITICAL,
                    f"Telemetry gap {telemetry_gap_s:.2f}s exceeds limit.",
                    "controller",
                    "Emergency simulation stop.",
                    "Stop requested.",
                    {"telemetry_gap_s": round(telemetry_gap_s, 3)},
                )
            )

        if (
            controller_last_seen_s is not None
            and controller_last_seen_s > self.controller_timeout_s
        ):
            events.append(
                _event(
                    "controller_timeout",
                    SafetySeverity.CRITICAL,
                    f"No controller update for {controller_last_seen_s:.2f}s.",
                    "controller",
                    "Emergency simulation stop.",
                    "Stop requested.",
                    {"controller_last_seen_s": round(controller_last_seen_s, 3)},
                )
            )

        if not sim_connected:
            events.append(
                _event(
                    "simulator_disconnect",
                    SafetySeverity.CRITICAL,
                    "The simulation session is disconnected.",
                    "simulator",
                    "Emergency simulation stop; hold state.",
                    "Hold requested.",
                )
            )

        if collisions > 0:
            events.append(
                _event(
                    "collision",
                    SafetySeverity.CRITICAL,
                    f"{collisions} simulated collision(s) detected.",
                    "simulator",
                    "Emergency simulation stop.",
                    "Stop requested.",
                    {"collisions": collisions},
                )
            )

        if lane_violation:
            events.append(
                _event(
                    "lane_invasion",
                    SafetySeverity.WARNING,
                    "Simulated lane boundary invaded.",
                    "planning",
                    "Correct lane keeping.",
                    "Warning raised.",
                )
            )

        if (
            prediction_uncertainty_m is not None
            and prediction_uncertainty_m > self.prediction_uncertainty_limit_m
        ):
            events.append(
                _event(
                    "prediction_uncertainty",
                    SafetySeverity.WARNING,
                    f"Prediction uncertainty {prediction_uncertainty_m:.2f}m above limit.",
                    "prediction",
                    "Increase following distance.",
                    "Warning raised.",
                    {"uncertainty_m": round(prediction_uncertainty_m, 3)},
                )
            )

        if not pre_execution_valid:
            events.append(
                _event(
                    "invalid_trajectory",
                    SafetySeverity.CRITICAL,
                    "Planner trajectory failed pre-execution validation.",
                    "planning",
                    "Reject trajectory; emergency simulation stop.",
                    "Stop requested.",
                )
            )

        new_emergency = False
        for event in events:
            if event["severity"] == SafetySeverity.CRITICAL.value:
                new_emergency = True
                if not self.emergency_active:
                    self.latched_reason = event["rule"]
        if new_emergency:
            self.emergency_active = True
        self.history.extend(events)

        counts = {severity: 0 for severity in ("info", "warning", "critical")}
        for event in events:
            counts[event["severity"]] += 1
        return {
            "emergency_active": self.emergency_active,
            "new_emergency": new_emergency,
            "latched_reason": self.latched_reason,
            "events": events,
            "counts": counts,
            "sensor_health": health,
        }


class EmergencyStopRecorder:
    """Measures emergency-stop latency inside the simulation loop."""

    def __init__(self, *, max_latency_s: float = 0.2):
        self.max_latency_s = max_latency_s
        self._records: list[dict] = []

    def trigger(self, reason: str, sim_time_s: float, source: str) -> dict:
        record = {
            "reason": reason,
            "source": source,
            "trigger_timestamp_s": round(sim_time_s, 4),
            "stop_timestamp_s": None,
            "latency_s": None,
            "required_response": "simulation_controller_stopped",
            "observed_response": None,
            "verification_outcome": "pending",
            "severity": SafetySeverity.CRITICAL.value,
        }
        self._records.append(record)
        return record

    def stop_applied(
        self, sim_time_s: float, observed_response: str = "simulation_controller_stopped"
    ) -> dict:
        if not self._records:
            raise RuntimeError("stop_applied called without a prior trigger")
        record = self._records[-1]
        latency = max(0.0, sim_time_s - record["trigger_timestamp_s"])
        record["stop_timestamp_s"] = round(sim_time_s, 4)
        record["latency_s"] = round(latency, 4)
        record["observed_response"] = observed_response
        record["verification_outcome"] = "pass" if latency <= self.max_latency_s else "fail"
        return record

    def records(self) -> list[dict]:
        return [dict(record) for record in self._records]

    def last(self) -> dict | None:
        return dict(self._records[-1]) if self._records else None
