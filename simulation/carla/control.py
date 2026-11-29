"""Virtual ego-vehicle control with strict simulation-session boundaries.

Commands only ever reach a CARLA actor inside a RUNNING session. There is no
path to real steering, throttle, brake, CAN, OBD-II or ECU hardware.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from simulation.carla.lifecycle import CarlaLiveUnavailable


@dataclass
class ControlCommand:
    throttle: float = 0.0
    brake: float = 0.0
    steer: float = 0.0
    reverse: bool = False
    source: str = "project_ai"
    issued_at: float = field(default_factory=time.time)
    ttl_s: float = 0.5

    def expired(self, now: float | None = None) -> bool:
        return (now or time.time()) - self.issued_at > self.ttl_s


class CarlaVehicleControlAdapter:
    """MODE A: Traffic Manager baseline. MODE B: project AI control.

    In MODE A the project AI must not send control; the baseline is explicitly
    the CARLA Traffic Manager and is never presented as project autonomy.
    """

    MODES = ("TRAFFIC_MANAGER", "PROJECT_AI")

    def __init__(self, connection, session, mode: str = "TRAFFIC_MANAGER", clock=time.time):
        if mode not in self.MODES:
            raise ValueError(f"mode must be one of {self.MODES}")
        self.connection = connection
        self.session = session
        self.mode = mode
        self.clock = clock
        self.commands_sent = 0
        self.commands_rejected = 0
        self.stale_rejected = 0
        self.emergency_latched = False
        self.last_command: dict | None = None
        self.last_rejection: str | None = None
        self.emergency_events: list[dict] = []

    # ------------------------------------------------------------------ mode
    def set_mode(self, mode: str) -> dict:
        if mode not in self.MODES:
            raise ValueError(f"mode must be one of {self.MODES}")
        self.mode = mode
        return {"mode": self.mode, "simulation_only": True}

    def validate_session(self) -> None:
        if getattr(self.session, "state", None) != "RUNNING":
            raise CarlaLiveUnavailable(
                f"Control refused: session is {getattr(self.session, 'state', 'UNKNOWN')}, not RUNNING."
            )
        vehicle = getattr(self.session, "vehicle", None)
        if vehicle is None or vehicle.actor_id is None:
            raise CarlaLiveUnavailable("Control refused: the session has no virtual ego vehicle.")
        if self.emergency_latched:
            raise CarlaLiveUnavailable(
                "Control refused: emergency stop is latched; reset it explicitly."
            )

    # -------------------------------------------------------------- commands
    def validate(self, command: ControlCommand, speed_mps: float | None = None) -> list[str]:
        issues: list[str] = []
        for name, value, low, high in (
            ("throttle", command.throttle, 0.0, 1.0),
            ("brake", command.brake, 0.0, 1.0),
            ("steer", command.steer, -1.0, 1.0),
        ):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                issues.append(f"{name} must be numeric")
            elif not math.isfinite(value) or not low <= float(value) <= high:
                issues.append(f"{name}={value} outside [{low}, {high}]")
        if command.throttle > 0.0 and command.brake > 0.0:
            issues.append("throttle and brake are mutually exclusive")
        if command.expired(self.clock()):
            issues.append("command_expired")
        if self.mode == "TRAFFIC_MANAGER" and command.source == "project_ai":
            issues.append("traffic_manager_baseline_active")
        if speed_mps is not None:
            profile = getattr(self.session.vehicle, "profile", None)
            if profile is not None and float(speed_mps) > profile.max_speed_mps * 1.05:
                if command.throttle > 0.0:
                    issues.append("speed_limit_exceeded")
        return issues

    def apply(self, command: ControlCommand, speed_mps: float | None = None) -> dict:
        if self.emergency_latched:
            self.commands_rejected += 1
            return self._reject("emergency_latched")
        if getattr(self.session, "state", None) != "RUNNING":
            self.commands_rejected += 1
            return self._reject(f"session_{getattr(self.session, 'state', 'unknown').lower()}")
        if getattr(self.session, "vehicle", None) is None or self.session.vehicle.actor_id is None:
            self.commands_rejected += 1
            return self._reject("no_ego_vehicle")
        issues = self.validate(command, speed_mps)
        if issues:
            self.commands_rejected += 1
            if "command_expired" in issues:
                self.stale_rejected += 1
            return self._reject("; ".join(issues))
        actor = self.connection.adapter._find_actor(self.session.vehicle.actor_id)
        control = self._build_control(command)
        actor.apply_control(control)
        self.commands_sent += 1
        self.last_command = {
            "throttle": round(float(command.throttle), 3),
            "brake": round(float(command.brake), 3),
            "steer": round(float(command.steer), 3),
            "reverse": bool(command.reverse),
            "source": command.source,
            "mode": self.mode,
            "issued_at": command.issued_at,
            "ttl_s": command.ttl_s,
            "simulation_session": self.session.session_id,
            "real_vehicle_control": False,
        }
        return {"accepted": True, "mode": self.mode, "command": self.last_command}

    def emergency_stop(self, reason: str) -> dict:
        self.emergency_latched = True
        event = {"reason": reason, "at": round(self.clock(), 3), "mode": self.mode}
        self.emergency_events.append(event)
        actor_id = getattr(getattr(self.session, "vehicle", None), "actor_id", None)
        applied = False
        if actor_id is not None:
            try:
                actor = self.connection.adapter._find_actor(actor_id)
                actor.apply_control(self._build_control(ControlCommand(brake=1.0, source="safety")))
                applied = True
            except Exception:  # noqa: BLE001 - the session may have lost the actor
                applied = False
        return {
            "latched": True,
            "brake_applied": applied,
            "reason": reason,
            "simulation_only": True,
        }

    def reset_emergency(self) -> dict:
        self.emergency_latched = False
        return {"latched": False}

    def status(self) -> dict:
        return {
            "mode": self.mode,
            "session_id": getattr(self.session, "session_id", None),
            "session_state": getattr(self.session, "state", None),
            "commands_sent": self.commands_sent,
            "commands_rejected": self.commands_rejected,
            "stale_rejected": self.stale_rejected,
            "emergency_latched": self.emergency_latched,
            "last_command": self.last_command,
            "last_rejection": self.last_rejection,
            "simulation_only": True,
            "real_vehicle_control": False,
        }

    def _reject(self, reason: str) -> dict:
        self.last_rejection = reason
        return {"accepted": False, "mode": self.mode, "reason": reason}

    def _build_control(self, command: ControlCommand):
        carla = getattr(self.connection.adapter, "carla", None)
        control_cls = getattr(carla, "VehicleControl", None)
        if control_cls is None:
            raise CarlaLiveUnavailable("CARLA VehicleControl is unavailable on this client.")
        return control_cls(
            throttle=float(command.throttle),
            steer=float(command.steer),
            brake=float(command.brake),
            hand_brake=False,
            reverse=bool(command.reverse),
        )
