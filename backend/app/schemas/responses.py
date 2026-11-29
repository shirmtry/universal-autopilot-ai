"""Typed response schemas (complex nested simulation payloads stay dictionaries)."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class HealthResponse(BaseModel):
    status: str
    app: str
    version: str
    environment: str
    timestamp: str
    database: str
    active_simulator: str
    simulation_status: str
    active_session_id: str | None = None
    websocket_clients: int = 0
    safety_boundary: str


class SimulatorInfo(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    available: bool
    backend: str
    real_vehicle_control: bool = False


class SessionResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    status: str
    session_id: str | None = None
    run_id: str | None = None
    scenario_id: str | None = None
    scenario_name: str | None = None
    map_id: str | None = None
    profile_id: str | None = None
    seed: int | None = None
    real_time: bool | None = None
    started_at: str | None = None
    sim_time: float | None = None
    tick: int | None = None
    done_reason: str | None = None
    error: str | None = None
    frame: dict[str, Any] | None = None
    summary: dict[str, Any] | None = None


class VehicleProfileResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    category: str
    simulated: bool = True
    is_builtin: bool = False


class ScenarioSummaryResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    scenario_id: str
    scenario_name: str
    description: str
    difficulty: str
    environment: str
    map_id: str
    vehicle_profile: str
    random_seed: int
    time_limit: float


class ScenarioDetailResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    scenario_id: str
    scenario_name: str
    description: str


class RunRecordResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    session_id: str | None = None
    scenario_id: str
    profile_id: str
    model_id: str
    perception_mode: str
    seed: int
    status: str
    started_at: str
    finished_at: str | None = None
    duration_s: float = 0.0
    distance_m: float = 0.0
    config: dict[str, Any] = Field(default_factory=dict)
    summary: dict[str, Any] = Field(default_factory=dict)


class SimulationEventResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: int | None = None
    run_id: str | None = None
    t: float
    type: str | None = None
    rule: str | None = None
    severity: str
    message: str
    data: dict[str, Any] = Field(default_factory=dict)


class RunEventsResponse(BaseModel):
    run_id: str
    events: list[SimulationEventResponse]
    safety_events: list[SimulationEventResponse]


class MetricDefinitionResponse(BaseModel):
    name: str
    label: str
    formula: str
    unit: str
    period: str
    source: str
    validity: str
    value: float | None = None


class MetricRecordResponse(BaseModel):
    name: str
    value: float | None = None
    unit: str
    formula: str
    period: str
    source: str
    validity: str


class ReportResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    run_id: str
    created_at: str
    outcome: str
    pass_fail: str
    evidence_path: str
    files: list[str] = Field(default_factory=list)


class AIModelResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    name: str
    version: str
    kind: str
    status: str
    validated: bool
    description: str


class BatchRunItem(BaseModel):
    run_id: str
    scenario_id: str
    scenario_name: str
    seed: int
    outcome: str
    success: bool
    metrics: dict[str, Any]


class BatchRunResponse(BaseModel):
    requested: int
    executed: int
    results: list[BatchRunItem]


class ReproducibilityResponse(BaseModel):
    run_id: str
    seed: int
    original_hash: str | None = None
    repeat_hash: str | None = None
    reproducible: bool
    repeat_ticks: int
    repeat_outcome: str


class SettingsResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    settings: dict[str, Any]


class SystemStatusResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    backend: dict[str, Any]
    database: dict[str, Any]
    active_simulator: str
    session: dict[str, Any]
    simulators: list[dict[str, Any]]
    resources: dict[str, Any]
    counts: dict[str, Any]
    safety_boundary: str
    timestamp: str


class ErrorResponse(BaseModel):
    error: dict[str, Any]
