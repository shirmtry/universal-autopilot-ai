"""Single-track vehicle dynamics used by the local simulator."""

from __future__ import annotations

import math
from dataclasses import dataclass

from .geometry import clamp, wrap_angle
from .profiles import VehicleProfile

MIN_DT = 1e-3
MAX_DT = 0.5


def validate_timestep(dt: float) -> float:
    """Return ``dt`` as a float after rejecting values that break integration.

    The simulator integrates a kinematic bicycle model explicitly, so a
    non-finite, non-positive or oversized step silently corrupts physics. This
    guard makes the timestep an explicit, checked contract instead of a magic
    constant.
    """
    if isinstance(dt, bool) or not isinstance(dt, (int, float)):
        raise ValueError("dt must be a real number")
    value = float(dt)
    if not math.isfinite(value):
        raise ValueError("dt must be finite")
    if value <= 0.0:
        raise ValueError("dt must be strictly positive")
    if value < MIN_DT:
        raise ValueError(f"dt must be >= {MIN_DT} s")
    if value > MAX_DT:
        raise ValueError(f"dt must be <= {MAX_DT} s for stable integration")
    return value


def validate_state(state: "VehicleState") -> None:
    values = (state.x, state.y, state.heading, state.speed, state.accel, state.steer)
    if any(not math.isfinite(v) for v in values):
        raise ValueError("vehicle state contains non-finite values")
    if state.speed < 0.0:
        raise ValueError("vehicle speed cannot be negative")


@dataclass
class VehicleState:
    x: float
    y: float
    heading: float
    speed: float
    accel: float = 0.0
    steer: float = 0.0


@dataclass(frozen=True)
class ControlCommand:
    throttle: float = 0.0
    brake: float = 0.0
    steer: float = 0.0
    emergency: bool = False


def braking_distance(speed_mps: float, decel_mps2: float) -> float:
    if decel_mps2 <= 0:
        return float("inf")
    return speed_mps * speed_mps / (2.0 * decel_mps2)


def step_vehicle(
    state: VehicleState,
    profile: VehicleProfile,
    command: ControlCommand,
    dt: float,
    friction: float = 1.0,
) -> VehicleState:
    dt = validate_timestep(dt)
    validate_state(state)
    if profile.wheelbase_m <= 0.0:
        raise ValueError("profile wheelbase_m must be positive")
    throttle = clamp(command.throttle, 0.0, 1.0)
    brake = clamp(command.brake, 0.0, 1.0)
    friction = clamp(friction, 0.1, 1.0)

    steer_limit = math.radians(profile.max_steer_deg)
    desired_steer = clamp(command.steer, -steer_limit, steer_limit)
    max_delta = math.radians(profile.max_steer_rate_deg_s) * dt
    steer = clamp(desired_steer, state.steer - max_delta, state.steer + max_delta)

    speed_ratio = clamp(state.speed / profile.max_speed_mps, 0.0, 1.0)
    engine_accel = throttle * profile.max_accel_mps2 * max(0.15, 1.0 - speed_ratio)
    decel = profile.emergency_decel_mps2 if command.emergency else profile.max_decel_mps2
    brake_accel = brake * decel * friction
    drag_accel = profile.drag_coefficient * 0.0025 * state.speed * state.speed
    rolling_accel = profile.rolling_resistance * 9.81
    accel = engine_accel - brake_accel - drag_accel - rolling_accel

    new_speed = max(0.0, state.speed + accel * dt)
    if new_speed > profile.max_speed_mps:
        new_speed = profile.max_speed_mps

    yaw_desired = (new_speed / profile.wheelbase_m) * math.tan(steer) * profile.steer_gain
    max_yaw = (profile.max_lateral_accel_mps2 * friction) / max(new_speed, 0.8)
    yaw_rate = clamp(yaw_desired, -max_yaw, max_yaw)

    heading = wrap_angle(state.heading + yaw_rate * dt)
    x = state.x + new_speed * math.cos(heading) * dt
    y = state.y + new_speed * math.sin(heading) * dt

    return VehicleState(
        x=x,
        y=y,
        heading=heading,
        speed=new_speed,
        accel=accel if new_speed > 0 else 0.0,
        steer=steer,
    )
