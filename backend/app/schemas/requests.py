"""Typed request bodies for the Universal Autopilot AI API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.app.models.registry import DEFAULT_RUN_MODEL

PerceptionMode = Literal["ground_truth", "demo_perception"]


class WeatherOverride(BaseModel):
    condition: str | None = Field(default=None, max_length=40)
    visibility: float | None = Field(default=None, ge=0.0, le=1.0)
    friction: float | None = Field(default=None, ge=0.1, le=1.0)
    ambient_lux: float | None = Field(default=None, ge=0.0, le=200000.0)


class SimulationStartRequest(BaseModel):
    scenario_id: str = Field(min_length=1, max_length=120)
    profile_id: str | None = Field(default=None, max_length=120)
    model_id: str = Field(default=DEFAULT_RUN_MODEL, max_length=120)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    perception_mode: PerceptionMode | None = None
    time_limit: float | None = Field(default=None, ge=5.0, le=600.0)
    ego_speed_kmh: float | None = Field(default=None, ge=0.0, le=200.0)
    weather: WeatherOverride | None = None
    dt: float | None = Field(default=None, ge=0.001, le=0.5)
    real_time: bool = True


class SessionControlRequest(BaseModel):
    session_id: str = Field(min_length=6, max_length=120)


class RunScenarioRequest(BaseModel):
    profile_id: str | None = Field(default=None, max_length=120)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    perception_mode: PerceptionMode | None = None
    time_limit: float | None = Field(default=None, ge=5.0, le=600.0)
    ego_speed_kmh: float | None = Field(default=None, ge=0.0, le=200.0)
    weather: WeatherOverride | None = None
    dt: float | None = Field(default=None, ge=0.001, le=0.5)


class BatchRunRequest(BaseModel):
    scenario_ids: list[str] = Field(min_length=1, max_length=30)
    repeats: int = Field(default=1, ge=1, le=10)
    seed_start: int | None = Field(default=None, ge=0, le=2**31 - 1)
    perception_mode: PerceptionMode | None = None
    profile_id: str | None = Field(default=None, max_length=120)


# ----------------------------------------------------------------- benchmarks
class BenchmarkRunRequest(BaseModel):
    scenario_ids: list[str] | None = Field(default=None, max_length=20)
    seeds: int = Field(default=10, ge=1, le=30)
    seed_start: int = Field(default=0, ge=0, le=2**31 - 1)
    model_id: str = Field(default=DEFAULT_RUN_MODEL, max_length=120)
    profile_id: str | None = Field(default=None, max_length=120)
    name: str | None = Field(default=None, max_length=120)
    baseline_benchmark_id: str | None = Field(default=None, max_length=120)


class BenchmarkCompareRequest(BaseModel):
    current_id: str = Field(min_length=3, max_length=120)
    baseline_id: str = Field(min_length=3, max_length=120)


# ------------------------------------------------------------------ vehicles
class Dimensions(BaseModel):
    length: float
    width: float
    height: float


class SteeringSpec(BaseModel):
    max_angle_deg: float
    max_rate_deg_s: float


class BrakingSpec(BaseModel):
    max_decel_mps2: float
    emergency_decel_mps2: float


class AccelerationSpec(BaseModel):
    max_accel_mps2: float


class DynamicsSpec(BaseModel):
    max_lateral_accel_mps2: float
    drag_coefficient: float = 0.3
    rolling_resistance: float = 0.012
    steer_gain: float = 1.0


class SensorChannel(BaseModel):
    enabled: bool = False
    range_m: float | None = None
    fov_deg: float | None = None


class SensorsSpec(BaseModel):
    camera: SensorChannel = Field(default_factory=SensorChannel)
    lidar: SensorChannel = Field(default_factory=SensorChannel)
    radar: SensorChannel = Field(default_factory=SensorChannel)


class VehicleProfileRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(min_length=2, max_length=60)
    name: str = Field(min_length=2, max_length=80)
    category: str = Field(min_length=2, max_length=60)
    description: str = ""
    dimensions: Dimensions
    mass_kg: float
    wheelbase_m: float
    max_speed_kmh: float
    steering: SteeringSpec
    braking: BrakingSpec
    acceleration: AccelerationSpec
    dynamics: DynamicsSpec
    sensors: SensorsSpec


# ----------------------------------------------------------------- scenarios
class ScenarioRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    scenario_id: str = Field(min_length=3, max_length=80)
    scenario_name: str = Field(min_length=3, max_length=120)
    description: str
    difficulty: Literal["easy", "medium", "hard"]
    environment: str
    map_id: str
    vehicle_profile: str
    traffic_configuration: dict[str, Any]
    weather_configuration: dict[str, Any]
    initial_conditions: dict[str, Any]
    random_seed: int = Field(ge=0, le=2**31 - 1)
    time_limit: float = Field(ge=5.0, le=600.0)
    expected_safety_properties: dict[str, Any]
    evaluation_configuration: dict[str, Any]
    sensor_configuration: dict[str, Any] = Field(default_factory=dict)
    scripted_events: list[dict[str, Any]] = Field(default_factory=list)
    tags: list[str] = Field(default_factory=list)


# ------------------------------------------------------------------ settings
class SettingsPayload(BaseModel):
    model_config = ConfigDict(extra="allow")

    default_simulator: str | None = None
    default_language: Literal["en", "vi"] | None = None
    simulation: dict[str, Any] | None = None
    sensors: dict[str, Any] | None = None
    logging: dict[str, Any] | None = None
    safety: dict[str, Any] | None = None
