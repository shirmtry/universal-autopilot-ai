"""Request models for the V3.1 CARLA API."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ControlMode = Literal["TRAFFIC_MANAGER", "PROJECT_AI"]
ProfileName = Literal["LOW", "STANDARD", "HIGH"]


class SessionStartRequest(BaseModel):
    vehicle_profile_id: str = "veh_sedan"
    spawn_index: int = Field(default=0, ge=0)
    blueprint_id: str | None = None
    camera: bool = True
    lidar: bool = True
    spawn_ego: bool = True
    control_mode: ControlMode = "TRAFFIC_MANAGER"
    profile: ProfileName | None = None
    map: str | None = None


class VehicleSpawnRequest(BaseModel):
    session_id: str
    vehicle_profile_id: str = "veh_sedan"
    spawn_index: int = Field(default=0, ge=0)
    blueprint_id: str | None = None
    camera: bool = True
    lidar: bool = True


class VehicleDestroyRequest(BaseModel):
    session_id: str


class ValidationRequest(BaseModel):
    frames: int = Field(default=10, ge=1, le=300)
    scenario_id: str = "SCN_06_SYNCHRONIZED_FRAMES"
    vehicle_profile_id: str = "veh_sedan"
    spawn_index: int = Field(default=0, ge=0)
    blueprint_id: str | None = None
    control_mode: ControlMode = "TRAFFIC_MANAGER"
    profile: ProfileName | None = None
    map: str | None = None
