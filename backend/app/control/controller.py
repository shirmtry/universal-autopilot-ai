"""Longitudinal PID + lateral pure-pursuit controller (simulation-only)."""

from __future__ import annotations

import math

from simulation.local_simulator.dynamics import ControlCommand
from simulation.local_simulator.geometry import clamp, wrap_angle
from simulation.local_simulator.profiles import VehicleProfile


class VehicleController:
    def __init__(self, profile: VehicleProfile):
        self.profile = profile
        self._integral = 0.0
        self._prev_error = 0.0

    def reset(self) -> None:
        self._integral = 0.0
        self._prev_error = 0.0

    def compute(self, ego: dict, plan: dict, dt: float, emergency: bool = False) -> dict:
        speed = float(ego["speed_mps"])
        target = float(plan["target_speed_mps"])
        error = target - speed
        self._integral = clamp(self._integral + error * dt, -5.0, 5.0)
        self._prev_error = error

        if emergency:
            throttle, brake = 0.0, 1.0
            mode = "emergency_brake"
        elif target <= 0.05:
            throttle = 0.0
            brake = 1.0 if speed > 0.05 else 1.0
            mode = "hold_stop"
        elif error > 0.15:
            throttle = clamp(0.45 * error + 0.12, 0.0, 1.0)
            brake = 0.0
            mode = "accelerate"
        elif error < -0.2:
            brake = clamp(-error * 0.32, 0.0, 1.0)
            throttle = 0.0
            mode = "decelerate"
        else:
            throttle = 0.16 if speed < target else 0.0
            brake = 0.0
            mode = "coast"

        tx, ty = plan["target_point"]
        distance = math.hypot(tx - ego["x"], ty - ego["y"])
        if distance < 0.5:
            steer = 0.0
        else:
            alpha = wrap_angle(math.atan2(ty - ego["y"], tx - ego["x"]) - ego["heading"])
            steer = math.atan2(2.0 * self.profile.wheelbase_m * math.sin(alpha), max(distance, 1.0))
        max_steer = math.radians(self.profile.max_steer_deg)
        steer = clamp(steer, -max_steer, max_steer)
        if speed < 0.3 and target <= 0.05:
            steer *= 0.5

        debug = {
            "mode": mode,
            "throttle": round(throttle, 3),
            "brake": round(brake, 3),
            "steer_deg": round(math.degrees(steer), 2),
            "speed_error_mps": round(error, 3),
            "target_speed_kmh": plan["target_speed_kmh"],
            "emergency": emergency,
        }
        command = ControlCommand(throttle=throttle, brake=brake, steer=steer, emergency=emergency)
        return {"command": command, "debug": debug}
