"""Independent safety monitor for a CARLA simulation session.

The monitor reads session telemetry, synchronized sensor status and control
state. It never trusts the planner or the camera model. It only issues
simulation-scoped stop/pause decisions.
"""

from __future__ import annotations

import time

STOP = "STOP"
PAUSE = "PAUSE"
ALLOW = "ALLOW"


class CarlaSafetyBridge:
    def __init__(self, session, control=None, clock=time.time):
        self.session = session
        self.control = control
        self.clock = clock
        self.last_decision: dict | None = None
        self._acknowledged_collisions = 0
        self._acknowledged_lane_invasions = 0

    def evaluate(
        self,
        observation: dict | None = None,
        control_status: dict | None = None,
        *,
        emergency: bool = False,
        now: float | None = None,
    ) -> dict:
        now = now or self.clock()
        triggers: list[dict] = []
        state = getattr(self.session, "state", "UNKNOWN")

        if emergency:
            triggers.append(
                {"code": "EMERGENCY_STOP", "detail": "operator requested emergency stop"}
            )
        if state not in ("RUNNING",):
            code = "SESSION_PAUSED" if state == "PAUSED" else "SESSION_NOT_RUNNING"
            triggers.append({"code": code, "detail": f"session state is {state}"})

        collisions = int(getattr(self.session, "collisions", 0))
        if collisions > self._acknowledged_collisions:
            triggers.append(
                {"code": "COLLISION", "detail": f"{collisions} collision event(s) recorded"}
            )
        lane = int(getattr(self.session, "lane_invasions", 0))
        if lane > self._acknowledged_lane_invasions:
            triggers.append(
                {"code": "LANE_INVASION", "detail": f"{lane} lane-invasion event(s) recorded"}
            )

        if observation is not None:
            missing = observation.get("missing_sensors") or []
            if "camera" in missing:
                triggers.append(
                    {
                        "code": "CAMERA_FRAME_MISSING",
                        "detail": "no camera frame for this simulation frame",
                    }
                )
            if "lidar" in missing:
                triggers.append(
                    {
                        "code": "LIDAR_FRAME_MISSING",
                        "detail": "no LiDAR sweep for this simulation frame",
                    }
                )

        status = (
            control_status
            if control_status is not None
            else (self.control.status() if self.control is not None else None)
        )
        if status is not None:
            if status.get("emergency_latched"):
                triggers.append(
                    {"code": "EMERGENCY_LATCHED", "detail": "emergency stop is latched"}
                )
            last = status.get("last_command")
            if status.get("mode") == "PROJECT_AI" and state == "RUNNING":
                if last is None:
                    triggers.append(
                        {"code": "COMMAND_TIMEOUT", "detail": "no project AI command has been sent"}
                    )
                else:
                    ttl = float(last.get("ttl_s", 0.5))
                    sent_at = last.get("issued_at")
                    if sent_at is not None and now - float(sent_at) > max(ttl, 0.5):
                        triggers.append(
                            {"code": "COMMAND_TIMEOUT", "detail": "last command exceeded its TTL"}
                        )
            if status.get("last_rejection"):
                triggers.append(
                    {"code": "INVALID_OR_STALE_COMMAND", "detail": str(status["last_rejection"])}
                )

        profile = getattr(getattr(self.session, "vehicle", None), "profile", None)
        speed = None
        if self.session.telemetry:
            speed = float(self.session.telemetry[-1].get("speed_mps", 0.0))
        if profile is not None and speed is not None and speed > profile.max_speed_mps * 1.05:
            triggers.append(
                {"code": "OVERSPEED", "detail": f"{speed:.1f} m/s exceeds profile limit"}
            )

        action = ALLOW
        severe = {
            "EMERGENCY_STOP",
            "EMERGENCY_LATCHED",
            "COLLISION",
            "SESSION_NOT_RUNNING",
            "COMMAND_TIMEOUT",
        }
        if any(t["code"] in severe for t in triggers):
            action = STOP
        elif triggers:
            action = PAUSE
        health = getattr(self.session, "health", None)
        decision = {
            "action": action,
            "triggers": triggers,
            "session_id": getattr(self.session, "session_id", None),
            "simulation_frame": getattr(health, "last_frame", None),
            "evaluated_at": round(now, 3),
            "simulation_only": True,
        }
        self.last_decision = decision
        return decision

    def enforce(self, decision: dict) -> dict:
        """Apply the decision to the control adapter; simulation actors only."""
        if decision["action"] == STOP and self.control is not None:
            reason = ",".join(t["code"] for t in decision["triggers"]) or "safety_stop"
            applied = self.control.emergency_stop(reason)
            return {"applied": True, **applied}
        return {"applied": False, "action": decision["action"]}

    def acknowledge(self) -> dict:
        self._acknowledged_collisions = int(getattr(self.session, "collisions", 0))
        self._acknowledged_lane_invasions = int(getattr(self.session, "lane_invasions", 0))
        return {
            "acknowledged_collisions": self._acknowledged_collisions,
            "acknowledged_lane_invasions": self._acknowledged_lane_invasions,
        }
