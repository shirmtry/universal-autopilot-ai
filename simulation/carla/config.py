"""Typed CARLA 1.0 configuration with LOW/STANDARD/HIGH resource profiles."""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

PROFILE_PRESETS: dict[str, dict] = {
    "LOW": {
        "camera": {"width": 640, "height": 360, "fov": 90.0},
        "lidar": {
            "channels": 16,
            "range_m": 30.0,
            "points_per_second": 60000,
            "rotation_frequency": 10.0,
            "noise_stddev": 0.0,
        },
        "max_traffic": 0,
    },
    "STANDARD": {
        "camera": {"width": 1280, "height": 720, "fov": 90.0},
        "lidar": {
            "channels": 32,
            "range_m": 60.0,
            "points_per_second": 120000,
            "rotation_frequency": 10.0,
            "noise_stddev": 0.0,
        },
        "max_traffic": 8,
    },
    "HIGH": {
        "camera": {"width": 1920, "height": 1080, "fov": 90.0},
        "lidar": {
            "channels": 64,
            "range_m": 100.0,
            "points_per_second": 300000,
            "rotation_frequency": 20.0,
            "noise_stddev": 0.02,
        },
        "max_traffic": 24,
    },
}

DEFAULTS = {
    "CARLA_HOST": "127.0.0.1",
    "CARLA_RPC_PORT": "2000",
    "CARLA_TIMEOUT": "10.0",
    "CARLA_VERSION": "1.0",
    "CARLA_FIXED_DELTA": "0.05",
    "CARLA_MAP": "Town01",
    "CARLA_RENDER_MODE": "normal",
    "CARLA_PROFILE": "LOW",
}


def _bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")


def parse_flat_yaml(text: str) -> dict[str, str]:
    """Parse the flat ``KEY: value`` subset used by ``config.example.yaml``."""
    values: dict[str, str] = {}
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line or ":" not in line:
            continue
        key, value = line.split(":", 1)
        values[key.strip().upper()] = value.strip().strip("\"'")
    return values


@dataclass(frozen=True)
class CarlaConfig:
    host: str = DEFAULTS["CARLA_HOST"]
    rpc_port: int = 2000
    timeout_s: float = 10.0
    expected_version: str = "1.0"
    fixed_delta_s: float = 0.05
    map_name: str = "Town01"
    render_mode: str = "normal"
    profile: str = "LOW"
    synchronous: bool = True
    sync_tolerance_s: float = 0.02
    sync_buffer_size: int = 120
    sensor: dict = field(default_factory=dict)
    max_traffic: int = 0
    evidence_retain_runs: int = 10

    @classmethod
    def from_env(cls, overrides: dict | None = None) -> CarlaConfig:
        values = {**DEFAULTS, **{k: v for k, v in os.environ.items() if k in DEFAULTS}}
        if overrides:
            values.update({str(k).upper(): str(v) for k, v in overrides.items()})
        return cls.from_values(values)

    @classmethod
    def from_yaml(cls, path: str | Path) -> CarlaConfig:
        text = Path(path).read_text(encoding="utf-8")
        return cls.from_values({**DEFAULTS, **parse_flat_yaml(text)})

    @classmethod
    def from_values(cls, values: dict[str, str]) -> CarlaConfig:
        profile = str(values.get("CARLA_PROFILE", "LOW")).upper()
        if profile not in PROFILE_PRESETS:
            profile = "LOW"
        preset = PROFILE_PRESETS[profile]
        sensor = json.loads(json.dumps(preset))
        raw_sensor = values.get("CARLA_SENSOR_CONFIG")
        if raw_sensor:
            sensor.update(json.loads(raw_sensor))
        return cls(
            host=str(values.get("CARLA_HOST", DEFAULTS["CARLA_HOST"])),
            rpc_port=int(values.get("CARLA_RPC_PORT", DEFAULTS["CARLA_RPC_PORT"])),
            timeout_s=float(values.get("CARLA_TIMEOUT", DEFAULTS["CARLA_TIMEOUT"])),
            expected_version=str(values.get("CARLA_VERSION", DEFAULTS["CARLA_VERSION"])),
            fixed_delta_s=float(values.get("CARLA_FIXED_DELTA", DEFAULTS["CARLA_FIXED_DELTA"])),
            map_name=str(values.get("CARLA_MAP", DEFAULTS["CARLA_MAP"])),
            render_mode=str(values.get("CARLA_RENDER_MODE", DEFAULTS["CARLA_RENDER_MODE"])),
            profile=profile,
            sensor=sensor,
            max_traffic=int(preset["max_traffic"]),
        )

    @property
    def no_rendering(self) -> bool:
        return self.render_mode.strip().lower() in ("no_rendering", "off", "none")

    def camera_spec(self) -> dict:
        return dict(self.sensor.get("camera", PROFILE_PRESETS[self.profile]["camera"]))

    def lidar_spec(self) -> dict:
        return dict(self.sensor.get("lidar", PROFILE_PRESETS[self.profile]["lidar"]))

    def to_public_dict(self) -> dict:
        return {
            "host": self.host,
            "rpc_port": self.rpc_port,
            "timeout_s": self.timeout_s,
            "expected_version": self.expected_version,
            "fixed_delta_s": self.fixed_delta_s,
            "map": self.map_name,
            "render_mode": self.render_mode,
            "profile": self.profile,
            "synchronous": self.synchronous,
            "camera": self.camera_spec(),
            "lidar": self.lidar_spec(),
            "max_traffic": self.max_traffic,
            "simulation_only": True,
            "real_vehicle_control": False,
        }


def host_is_approved(values: dict[str, str] | None = None) -> bool:
    """Localhost or an explicitly approved private host only."""
    values = values or os.environ
    approved = values.get("CARLA_APPROVED_HOSTS", "").split(",")
    host = values.get("CARLA_HOST", "127.0.0.1")
    return host in ("127.0.0.1", "localhost", "::1") or host in {
        item.strip() for item in approved if item.strip()
    }


def live_enabled(values: dict[str, str] | None = None) -> bool:
    return _bool((values or os.environ).get("UAA_CARLA_LIVE"))
