"""Optional CARLA adapter (simulation-only).

This module contains two layers:

* :class:`CarlaAdapter` — the V2 detection/connection probe. It never reports
  availability without a real probe and never exposes a real-vehicle control path.
* :class:`CarlaV3Adapter` — a richer session adapter for CARLA 1.0: version gate,
  synchronous mode ownership, blueprint discovery, vehicle spawning, camera/LiDAR
  attachment with bounded queues, and deterministic actor cleanup.

Nothing here communicates with a real vehicle, actuators, CAN/OBD-II/ECUs or ROS 2
control topics. A connection is only reported after a real client connects.
"""

from __future__ import annotations

import importlib.util
import os
import socket
from collections import deque
from dataclasses import dataclass, field
from typing import Any

SUPPORTED_CARLA_VERSIONS = ("0.9.13", "0.9.14", "0.9.15", "0.9.16", "1.0")
CARLA_1_0_TARGET = "1.0"


@dataclass
class CarlaStatus:
    available: bool
    package_installed: bool
    server_reachable: bool
    host: str
    port: int
    version: str | None
    reason: str

    def to_dict(self) -> dict:
        return {
            "id": "carla",
            "name": "CARLA simulator",
            "available": self.available,
            "package_installed": self.package_installed,
            "server_reachable": self.server_reachable,
            "host": self.host,
            "port": self.port,
            "version": self.version,
            "supported_versions": list(SUPPORTED_CARLA_VERSIONS),
            "reason": self.reason,
            "real_vehicle_control": False,
            "notes": "Simulation-only adapter. No vehicle actuator, CAN or ECU access.",
        }


class CarlaAdapter:
    def __init__(self, host: str | None = None, port: int | None = None):
        self.host = host or os.environ.get("CARLA_HOST", "127.0.0.1")
        self.port = int(port or os.environ.get("CARLA_PORT", "2000"))
        self.client = None

    def detect(self, probe_server: bool = True) -> CarlaStatus:
        installed = importlib.util.find_spec("carla") is not None
        reachable = False
        if probe_server:
            try:
                with socket.create_connection((self.host, self.port), timeout=0.4):
                    reachable = True
            except OSError:
                reachable = False
        if not installed:
            reason = "Python package 'carla' is not installed in this environment."
        elif not reachable:
            reason = f"No CARLA server responded on {self.host}:{self.port}."
        else:
            reason = "CARLA package and server detected; call connect() to verify the version."
        return CarlaStatus(
            available=installed and reachable,
            package_installed=installed,
            server_reachable=reachable,
            host=self.host,
            port=self.port,
            version=None,
            reason=reason,
        )

    def connect(self, timeout_s: float = 5.0) -> dict:
        """Open a real connection. Raises RuntimeError when unavailable."""
        status = self.detect()
        if not status.available:
            raise RuntimeError(f"CARLA unavailable: {status.reason}")
        import carla  # noqa: WPS433 - optional dependency

        self.client = carla.Client(self.host, self.port)
        self.client.set_timeout(timeout_s)
        world = self.client.get_world()
        version = getattr(self.client, "get_client_version", lambda: "unknown")()
        status.version = str(version)
        status.reason = "Connected to a live CARLA simulation server."
        return {
            "status": status.to_dict(),
            "map": world.get_map().name,
            "simulation_only": True,
        }

    def disconnect(self) -> None:
        self.client = None


# --------------------------------------------------------------------------- V3
class CarlaVersionMismatch(RuntimeError):
    """Raised when the client and server major.minor versions do not match."""


def _major(version: str | None) -> str | None:
    if not version:
        return None
    parts = str(version).strip().split(".")
    if len(parts) >= 2 and parts[0].isdigit():
        return f"{parts[0]}.{parts[1]}"
    return parts[0] if parts else None


@dataclass
class CarlaSessionState:
    connected: bool = False
    server_version: str | None = None
    client_version: str | None = None
    map_name: str | None = None
    synchronous_mode: bool | None = None
    fixed_delta_s: float | None = None
    no_rendering_mode: bool | None = None
    actors: list[int] = field(default_factory=list)
    sensors: list[int] = field(default_factory=list)
    owns_world_settings: bool = False
    reason: str = "Not connected."
    last_tick: int = 0
    last_warning: str | None = None


class CarlaV3Adapter:
    """Stateful CARLA 1.0 session adapter (simulation-only)."""

    def __init__(self, host: str | None = None, port: int | None = None):
        self.probe = CarlaAdapter(host=host, port=port)
        self.host = self.probe.host
        self.port = self.probe.port
        self.client: Any | None = None
        self.world: Any | None = None
        self.carla: Any | None = None
        self.traffic_manager: Any | None = None
        self.state = CarlaSessionState()
        self._measurements: dict[int, deque] = {}
        self._sensor_meta: dict[int, dict] = {}
        self._actor_meta: dict[int, dict] = {}
        self._max_queue = 4

    # ------------------------------------------------------------- lifecycle
    def detect(self, probe_server: bool = True) -> dict:
        return self.probe.detect(probe_server=probe_server).to_dict()

    def status(self) -> dict:
        state = self.state
        return {
            "id": "carla",
            "target_version": CARLA_1_0_TARGET,
            "support_status": "LIVE_SUPPORTED" if self._host_ok() else "BLOCKED_BY_HARDWARE",
            "host": self.host,
            "port": self.port,
            "connected": state.connected,
            "server_version": state.server_version,
            "client_version": state.client_version,
            "map": state.map_name,
            "synchronous_mode": state.synchronous_mode,
            "fixed_delta_s": state.fixed_delta_s,
            "no_rendering_mode": state.no_rendering_mode,
            "actors": len(state.actors),
            "sensors": len(state.sensors),
            "owns_world_settings": state.owns_world_settings,
            "reason": state.reason,
            "real_vehicle_control": False,
            "simulation_only": True,
        }

    def _host_ok(self) -> bool:
        # Hardware gate is decided by scripts/v3_environment_report.py; this env
        # flag lets an external workstation advertise a compatible host.
        return os.environ.get("UAA_CARLA_HOST_OK", "").strip().lower() in ("1", "true", "yes")

    def connect(
        self,
        timeout_s: float = 10.0,
        expected_version: str | None = CARLA_1_0_TARGET,
    ) -> dict:
        if self.state.connected:
            return self.status()
        probe = self.probe.detect()
        if not probe.available:
            self.state.reason = probe.reason
            raise RuntimeError(f"CARLA unavailable: {probe.reason}")
        import carla  # noqa: WPS433 - optional dependency

        self.carla = carla
        self.client = carla.Client(self.host, self.port)
        self.client.set_timeout(timeout_s)
        try:
            self.world = self.client.get_world()
        except Exception as exc:  # noqa: BLE001 - boundary with external process
            self.client = None
            self.state.reason = f"CARLA connection failed: {exc}"
            raise RuntimeError(self.state.reason) from exc

        client_version = self._safe_call(self.client, "get_client_version")
        server_version = self._safe_call(self.client, "get_server_version")
        self.state.client_version = str(client_version) if client_version else None
        self.state.server_version = str(server_version) if server_version else None
        if expected_version:
            actual = _major(self.state.server_version or self.state.client_version)
            if actual and _major(expected_version) and actual != _major(expected_version):
                self.disconnect()
                message = (
                    f"CARLA version mismatch: expected {expected_version}, "
                    f"server {self.state.server_version}, client {self.state.client_version}. "
                    "Refusing to mix client/server versions."
                )
                self.state.reason = message
                raise CarlaVersionMismatch(message)
        self.traffic_manager = self._safe_call(self.client, "get_trafficmanager")
        self.state.connected = True
        self.state.map_name = self._map_name()
        self.state.reason = "Connected to a live CARLA simulation server."
        self._read_world_settings()
        return self.status()

    def disconnect(self) -> None:
        try:
            self.cleanup()
        finally:
            self.state = CarlaSessionState(reason="Disconnected.")
            self.world = None
            self.client = None
            self.traffic_manager = None
            self.carla = None
            self._measurements.clear()
            self._sensor_meta.clear()
            self._actor_meta.clear()

    def _require_connected(self) -> None:
        if not self.state.connected or self.world is None:
            raise RuntimeError(f"CARLA is not connected: {self.state.reason}")

    # -------------------------------------------------------------- discovery
    def list_maps(self) -> list[str]:
        self._require_connected()
        maps = self._safe_call(self.client, "get_available_maps") or []
        return [str(m) for m in maps]

    def list_vehicle_blueprints(self) -> list[dict]:
        self._require_connected()
        library = self._safe_call(self.world, "get_blueprint_library")
        if library is None:
            return []
        filtered = self._safe_call(library, "filter", "vehicle.*") or []
        out = []
        for bp in filtered:
            bp_id = getattr(bp, "id", None)
            if bp_id:
                out.append({"id": str(bp_id), "is_vehicle": True})
        return out

    def list_spawn_points(self) -> list[dict]:
        self._require_connected()
        carla_map = self._safe_call(self.world, "get_map")
        points = self._safe_call(carla_map, "get_spawn_points") or []
        out = []
        for index, transform in enumerate(points):
            location = getattr(transform, "location", None)
            out.append(
                {
                    "index": index,
                    "x": round(float(getattr(location, "x", 0.0)), 2),
                    "y": round(float(getattr(location, "y", 0.0)), 2),
                    "z": round(float(getattr(location, "z", 0.0)), 2),
                }
            )
        return out

    # --------------------------------------------------------- world settings
    def _read_world_settings(self) -> None:
        settings = self._safe_call(self.world, "get_settings")
        if settings is None:
            return
        self.state.synchronous_mode = bool(getattr(settings, "synchronous_mode", False))
        self.state.fixed_delta_s = float(getattr(settings, "fixed_delta_seconds", 0.0) or 0.0)
        self.state.no_rendering_mode = bool(getattr(settings, "no_rendering_mode", False))

    def set_synchronous(self, enabled: bool, fixed_delta_s: float = 0.05) -> dict:
        self._require_connected()
        if self.state.owns_world_settings is False and self.state.synchronous_mode and not enabled:
            raise RuntimeError("Another orchestrator owns world settings; refusing to mutate them.")
        settings = self._safe_call(self.world, "get_settings")
        if settings is None:
            raise RuntimeError("CARLA world settings are unavailable.")
        settings.synchronous_mode = enabled
        settings.fixed_delta_seconds = max(0.01, float(fixed_delta_s)) if enabled else 0.0
        self._safe_call(self.world, "apply_settings", settings)
        self.state.synchronous_mode = enabled
        self.state.fixed_delta_s = settings.fixed_delta_seconds
        self.state.owns_world_settings = enabled
        if self.traffic_manager is not None and enabled:
            self._safe_call(self.traffic_manager, "set_synchronous_mode", True)
        return self.status()

    def set_weather(self, weather: dict) -> dict:
        self._require_connected()
        params_cls = getattr(self.carla, "WeatherParameters", None)
        if params_cls is None:
            raise RuntimeError("CARLA WeatherParameters are unavailable.")
        params = params_cls(
            cloudiness=float(weather.get("cloudiness", 20.0)),
            precipitation=float(weather.get("precipitation", 0.0)),
            fog_density=float(weather.get("fog_density", 0.0)),
            sun_altitude_angle=float(weather.get("sun_altitude_angle", 45.0)),
        )
        self._safe_call(self.world, "set_weather", params)
        return {"weather": weather, "applied": True}

    def tick(self, wait_s: float | None = None) -> int | None:
        self._require_connected()
        if not self.state.synchronous_mode:
            self.state.last_warning = "tick() called in asynchronous mode; no-op."
            return None
        if wait_s is None:
            frame = self._safe_call(self.world, "tick")
        else:
            frame = self._safe_call(self.world, "tick", wait_s)
        if frame is not None:
            self.state.last_tick = int(getattr(frame, "frame", self.state.last_tick + 1))
        return self.state.last_tick

    # ------------------------------------------------------ vehicle lifecycle
    def spawn_vehicle(self, blueprint_id: str | None = None, spawn_index: int = 0) -> dict:
        self._require_connected()
        library = self._safe_call(self.world, "get_blueprint_library")
        blueprint = None
        if library is not None:
            if blueprint_id:
                blueprint = self._safe_call(library, "find", blueprint_id)
            else:
                candidates = self._safe_call(library, "filter", "vehicle.*") or []
                blueprint = candidates[0] if candidates else None
        if blueprint is None:
            raise RuntimeError(f"CARLA vehicle blueprint '{blueprint_id}' not found.")
        carla_map = self._safe_call(self.world, "get_map")
        spawn_points = self._safe_call(carla_map, "get_spawn_points") or []
        if not spawn_points:
            raise RuntimeError("CARLA map exposes no spawn points.")
        transform = spawn_points[min(max(spawn_index, 0), len(spawn_points) - 1)]
        actor = self._safe_call(self.world, "spawn_actor", blueprint, transform)
        if actor is None:
            raise RuntimeError("CARLA refused to spawn the virtual vehicle.")
        actor_id = int(getattr(actor, "id", -1))
        self.state.actors.append(actor_id)
        location = getattr(transform, "location", None)
        self._actor_meta[actor_id] = {
            "blueprint_id": str(getattr(blueprint, "id", blueprint_id or "unknown")),
            "spawn_index": spawn_index,
            "x": round(float(getattr(location, "x", 0.0)), 2),
            "y": round(float(getattr(location, "y", 0.0)), 2),
        }
        return {"actor_id": actor_id, **self._actor_meta[actor_id], "simulation_only": True}

    def vehicle_state(self, actor_id: int) -> dict:
        self._require_connected()
        actor = self._find_actor(actor_id)
        transform = self._safe_call(actor, "get_transform")
        velocity = self._safe_call(actor, "get_velocity")
        location = getattr(transform, "location", None)
        rotation = getattr(transform, "rotation", None)
        speed = 0.0
        if velocity is not None:
            speed = (
                float(getattr(velocity, "x", 0.0)) ** 2
                + float(getattr(velocity, "y", 0.0)) ** 2
                + float(getattr(velocity, "z", 0.0)) ** 2
            ) ** 0.5
        return {
            "actor_id": actor_id,
            "x": round(float(getattr(location, "x", 0.0)), 3),
            "y": round(float(getattr(location, "y", 0.0)), 3),
            "z": round(float(getattr(location, "z", 0.0)), 3),
            "yaw": round(float(getattr(rotation, "yaw", 0.0)), 3),
            "speed_mps": round(speed, 3),
            "speed_kmh": round(speed * 3.6, 1),
        }

    def _find_actor(self, actor_id: int) -> Any:
        world = self.world
        actors = self._safe_call(world, "get_actors") or []
        for actor in actors:
            if int(getattr(actor, "id", -1)) == int(actor_id):
                return actor
        raise RuntimeError(f"CARLA actor {actor_id} is not present in the world.")

    # ---------------------------------------------------------- sensor attach
    def attach_camera(
        self,
        parent_id: int,
        *,
        sensor_id: str = "camera_rgb_front",
        blueprint: str = "sensor.camera.rgb",
        width: int = 640,
        height: int = 360,
        fov: float = 90.0,
        x: float = 1.6,
        z: float = 1.4,
    ) -> dict:
        return self._attach_sensor(
            parent_id,
            sensor_id=sensor_id,
            blueprint=blueprint,
            kind="camera",
            attributes={
                "image_size_x": str(width),
                "image_size_y": str(height),
                "fov": str(fov),
            },
            transform=(x, 0.0, z),
        )

    def attach_lidar(
        self,
        parent_id: int,
        *,
        sensor_id: str = "lidar_top",
        blueprint: str = "sensor.lidar.ray_cast",
        channels: int = 32,
        points_per_second: int = 100000,
        range_m: float = 60.0,
        rotation_frequency: float = 10.0,
        x: float = 0.0,
        z: float = 2.2,
    ) -> dict:
        return self._attach_sensor(
            parent_id,
            sensor_id=sensor_id,
            blueprint=blueprint,
            kind="lidar",
            attributes={
                "channels": str(channels),
                "points_per_second": str(points_per_second),
                "range": str(range_m),
                "rotation_frequency": str(rotation_frequency),
            },
            transform=(x, 0.0, z),
        )

    def _attach_sensor(
        self,
        parent_id: int,
        *,
        sensor_id: str,
        blueprint: str,
        kind: str,
        attributes: dict,
        transform: tuple[float, float, float],
    ) -> dict:
        self._require_connected()
        library = self._safe_call(self.world, "get_blueprint_library")
        bp = self._safe_call(library, "find", blueprint)
        if bp is None:
            raise RuntimeError(f"CARLA sensor blueprint '{blueprint}' not found.")
        for key, value in attributes.items():
            self._safe_call(getattr(bp, "set_attribute", None), key, value)
        parent = self._find_actor(parent_id)
        carla_transform = self._make_transform(transform)
        sensor = self._safe_call(self.world, "spawn_actor", bp, carla_transform, attach_to=parent)
        if sensor is None:
            raise RuntimeError("CARLA refused to attach the sensor.")
        handle = int(getattr(sensor, "id", -1))
        self._measurements[handle] = deque(maxlen=self._max_queue)
        self._sensor_meta[handle] = {
            "sensor_id": sensor_id,
            "kind": kind,
            "blueprint": blueprint,
            "attributes": dict(attributes),
        }
        self.state.sensors.append(handle)
        listen = getattr(sensor, "listen", None)
        if callable(listen):
            listen(lambda data, h=handle: self._on_measurement(h, data))
        return {"handle": handle, "sensor_id": sensor_id, "kind": kind}

    def _make_transform(self, xyz: tuple[float, float, float]) -> Any:
        transform_cls = getattr(self.carla, "Transform", None)
        if transform_cls is None:
            return xyz
        try:
            return transform_cls(xyz)  # simple fake-friendly constructor
        except TypeError:
            location_cls = getattr(self.carla, "Location", None)
            location = location_cls(*xyz) if location_cls else xyz
            return transform_cls(location)

    def _on_measurement(self, handle: int, data: Any) -> None:
        queue = self._measurements.get(handle)
        if queue is None:
            return
        # Bounded queue: a slow consumer drops the oldest frame, never grows memory.
        queue.append(data)

    def latest_measurement(self, sensor_id: str) -> Any | None:
        handle = self._handle_for(sensor_id)
        queue = self._measurements.get(handle) if handle is not None else None
        if not queue:
            return None
        return queue[-1]

    def drain_measurements(self, sensor_id: str) -> list[Any]:
        handle = self._handle_for(sensor_id)
        queue = self._measurements.get(handle) if handle is not None else None
        if not queue:
            return []
        items = list(queue)
        queue.clear()
        return items

    def sensor_status(self) -> list[dict]:
        out = []
        for handle, meta in self._sensor_meta.items():
            queue = self._measurements.get(handle)
            out.append(
                {
                    **meta,
                    "handle": handle,
                    "attached": handle in self.state.sensors,
                    "queued": len(queue) if queue is not None else 0,
                    "dropped_bounded": queue is not None and queue.maxlen == len(queue),
                }
            )
        return out

    def _handle_for(self, sensor_id: str) -> int | None:
        for handle, meta in self._sensor_meta.items():
            if meta.get("sensor_id") == sensor_id:
                return handle
        return None

    # ------------------------------------------------------------------ cleanup
    def cleanup(self) -> dict:
        destroyed = {"actors": 0, "sensors": 0, "errors": []}
        if self.world is not None:
            for handle in list(self.state.sensors):
                if self._destroy(handle):
                    destroyed["sensors"] += 1
            for actor_id in list(self.state.actors):
                if self._destroy(actor_id):
                    destroyed["actors"] += 1
        self.state.sensors.clear()
        self.state.actors.clear()
        self._sensor_meta.clear()
        self._measurements.clear()
        self._actor_meta.clear()
        return destroyed

    def _destroy(self, actor_id: int) -> bool:
        try:
            actor = self._find_actor(actor_id)
        except RuntimeError:
            return False
        try:
            destroy = getattr(actor, "destroy", None)
            if callable(destroy):
                destroy()
            return True
        except Exception as exc:  # noqa: BLE001 - boundary with external process
            self.state.last_warning = f"destroy({actor_id}) failed: {exc}"
            return False

    # ----------------------------------------------------------------- helpers
    @staticmethod
    def _safe_call(target: Any, name: str, *args: Any, **kwargs: Any) -> Any:
        if target is None:
            return None
        method = getattr(target, name, None)
        if not callable(method):
            return None
        try:
            return method(*args, **kwargs)
        except Exception:  # noqa: BLE001 - external process may raise anything
            return None

    def _map_name(self) -> str | None:
        carla_map = self._safe_call(self.world, "get_map")
        name = getattr(carla_map, "name", None)
        return str(name) if name else None
