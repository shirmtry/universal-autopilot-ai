"""Lifecycle of one isolated CARLA live-validation session.

A session owns the world settings it changes, spawns exactly one virtual ego
vehicle, attaches the RGB camera and LiDAR, and advances the simulation in
synchronous mode only. Frame matching is done by CARLA frame ID.
"""

from __future__ import annotations

import time
import uuid
from collections import deque

from simulation.carla.config import CarlaConfig, live_enabled
from simulation.carla.connection import (
    CarlaConnectionManager,
    CarlaHealthMonitor,
    CarlaWorldManager,
)
from simulation.carla.lifecycle import CarlaLiveUnavailable
from simulation.carla.sensors import CarlaLidarSensor, CarlaRgbCamera
from simulation.carla.sync import SensorSynchronizationManager
from simulation.carla.vehicle import CarlaVehicleManager

SESSION_STATES = ("IDLE", "RUNNING", "PAUSED", "STOPPED", "ERROR")


class CarlaSessionManager:
    def __init__(self, config: CarlaConfig | None = None, session_id: str | None = None):
        self.config = config or CarlaConfig.from_env()
        self.session_id = session_id or uuid.uuid4().hex
        self.connection = CarlaConnectionManager(
            host=self.config.host,
            rpc_port=self.config.rpc_port,
            expected_version=self.config.expected_version,
            timeout_s=self.config.timeout_s,
        )
        self.world = CarlaWorldManager(self.connection)
        self.health = CarlaHealthMonitor()
        self.vehicle: CarlaVehicleManager | None = None
        self.camera: CarlaRgbCamera | None = None
        self.lidar: CarlaLidarSensor | None = None
        self._last_raw: dict[str, object] = {}
        self.sync: SensorSynchronizationManager | None = None
        self.state = "IDLE"
        self.reason = "Session has not been started."
        self.started_at: float | None = None
        self.collisions = 0
        self.lane_invasions = 0
        self.frames: deque[dict] = deque(maxlen=600)
        self.telemetry: deque[dict] = deque(maxlen=600)
        self.events: deque[dict] = deque(maxlen=600)

    # ------------------------------------------------------------- lifecycle
    def start(
        self,
        *,
        vehicle_profile_id: str = "veh_sedan",
        spawn_index: int = 0,
        blueprint_id: str | None = None,
        camera_on: bool = True,
        lidar_on: bool = True,
        spawn_ego: bool = True,
    ) -> dict:
        if not live_enabled():
            raise CarlaLiveUnavailable(
                "Live CARLA sessions are disabled. Set UAA_CARLA_LIVE=1 to allow one."
            )
        if self.state == "RUNNING":
            raise RuntimeError("This session is already running.")
        status = self.connection.connect()
        try:
            self._ensure_map()
            if self.config.synchronous:
                self.connection.adapter.set_synchronous(True, self.config.fixed_delta_s)
            self.vehicle = CarlaVehicleManager(
                self.connection, vehicle_profile_id=vehicle_profile_id, role_name="hero"
            )
            if spawn_ego:
                self._spawn_and_attach(spawn_index, blueprint_id, camera_on, lidar_on)
        except Exception:
            self.connection.adapter.cleanup()
            self.connection.disconnect()
            self.state = "ERROR"
            raise
        self.sync = SensorSynchronizationManager(
            tolerance_s=self.config.sync_tolerance_s,
            buffer_size=self.config.sync_buffer_size,
            session_id=self.session_id,
        )
        self.started_at = time.time()
        self.state = "RUNNING"
        self.reason = "Synchronous CARLA session running with live sensors."
        self._event("session_started", {"map": status.get("map"), "profile": self.config.profile})
        return self.status()

    def _spawn_and_attach(
        self,
        spawn_index: int = 0,
        blueprint_id: str | None = None,
        camera_on: bool = True,
        lidar_on: bool = True,
    ) -> None:
        self.vehicle.spawn(spawn_index=spawn_index, blueprint_id=blueprint_id)
        mounts = self.vehicle.sensor_mounts()
        if camera_on:
            self.camera = CarlaRgbCamera(
                self.connection.adapter,
                self.vehicle.actor_id,
                self.config.camera_spec(),
                mounts["camera"],
            )
            self.camera.attach()
        if lidar_on:
            self.lidar = CarlaLidarSensor(
                self.connection.adapter,
                self.vehicle.actor_id,
                self.config.lidar_spec(),
                mounts["lidar"],
            )
            self.lidar.attach()
        self._attach_event_sensors()
        self._event(
            "ego_spawned",
            {"actor_id": self.vehicle.actor_id, "blueprint_id": self.vehicle.blueprint_id},
        )

    def spawn_ego(
        self,
        *,
        vehicle_profile_id: str = "veh_sedan",
        spawn_index: int = 0,
        blueprint_id: str | None = None,
        camera_on: bool = True,
        lidar_on: bool = True,
    ) -> dict:
        if self.state != "RUNNING":
            raise RuntimeError(f"cannot spawn into a session in state {self.state}")
        if self.vehicle is None or self.vehicle.actor_id is not None:
            raise RuntimeError("This session already has an ego vehicle.")
        if self.vehicle.profile.id != vehicle_profile_id:
            self.vehicle = CarlaVehicleManager(
                self.connection, vehicle_profile_id=vehicle_profile_id, role_name="hero"
            )
        self._spawn_and_attach(spawn_index, blueprint_id, camera_on, lidar_on)
        return self.status()

    def destroy_ego(self) -> dict:
        adapter = self.connection.adapter
        destroyed = {"sensors": 0, "actor": False}
        for sensor in (self.camera, self.lidar):
            if sensor is not None and sensor.handle is not None:
                if adapter._destroy(sensor.handle):
                    destroyed["sensors"] += 1
                if sensor.handle in adapter.state.sensors:
                    adapter.state.sensors.remove(sensor.handle)
                self._last_raw.pop(sensor.kind, None)
        self.camera = None
        self.lidar = None
        if self.vehicle is not None:
            destroyed["actor"] = self.vehicle.destroy()
        self._event("ego_destroyed", destroyed)
        return {"cleanup": destroyed, **self.status()}

    def _attach_event_sensors(self) -> None:
        """Collision and lane-invasion sensors feed the independent safety bridge."""
        adapter = self.connection.adapter
        for kind, blueprint, sensor_id in (
            ("collision", "sensor.other.collision", "collision_events"),
            ("lane_invasion", "sensor.other.lane_invasion", "lane_events"),
        ):
            try:
                adapter._attach_sensor(
                    self.vehicle.actor_id,
                    sensor_id=sensor_id,
                    blueprint=blueprint,
                    kind=kind,
                    attributes={},
                    transform=(0.0, 0.0, 0.0),
                )
            except Exception:  # noqa: BLE001 - optional safety sensors
                self._event("event_sensor_unavailable", {"blueprint": blueprint})

    def _ensure_map(self) -> None:
        current = self.world.current_map() or ""
        target = self.config.map_name
        if target and target not in current:
            try:
                self.world.load_map(target)
            except (ValueError, CarlaLiveUnavailable):
                # A running server may expose only the already-loaded map.
                self._event("map_load_skipped", {"target": target, "current": current})

    def pause(self) -> dict:
        if self.state != "RUNNING":
            raise RuntimeError(f"cannot pause a session in state {self.state}")
        self.state = "PAUSED"
        self.reason = "Session paused; world is not being ticked."
        self._event("session_paused", {})
        return self.status()

    def resume(self) -> dict:
        if self.state != "PAUSED":
            raise RuntimeError(f"cannot resume a session in state {self.state}")
        self.state = "RUNNING"
        self.reason = "Session resumed."
        self._event("session_resumed", {})
        return self.status()

    def stop(self) -> dict:
        cleanup = {"actors": 0, "sensors": 0, "errors": []}
        if self.connection.connected:
            cleanup = self.connection.adapter.cleanup()
            self.connection.disconnect()
        self.state = "STOPPED"
        self.reason = "Session stopped; CARLA actors destroyed and client disconnected."
        self._event("session_stopped", cleanup)
        return {"cleanup": cleanup, **self.status()}

    # ---------------------------------------------------------------- frames
    def tick(self, timeout_s: float = 2.0) -> dict:
        if self.state != "RUNNING":
            raise RuntimeError(f"cannot tick a session in state {self.state}")
        adapter = self.connection.require_connected()
        frame = adapter.tick()
        if frame is None:
            raise RuntimeError("CARLA did not return a frame; is synchronous mode owned here?")
        self._collect_measurements(int(frame), timeout_s)
        self.collisions += len(adapter.drain_measurements("collision_events"))
        self.lane_invasions += len(adapter.drain_measurements("lane_events"))
        simulation_timestamp = int(frame) * self.config.fixed_delta_s
        observation = self.sync.resolve(int(frame), simulation_timestamp)
        telemetry = self.vehicle.telemetry()
        telemetry.update(
            {
                "session_id": self.session_id,
                "simulation_frame": int(frame),
                "simulation_timestamp": round(simulation_timestamp, 4),
            }
        )
        self.frames.append(observation)
        self.telemetry.append(telemetry)
        self.health.note_tick(int(frame))
        for kind, present in (
            ("camera", observation["camera_frame"] is not None),
            ("lidar", observation["lidar_frame"] is not None),
        ):
            if present:
                self.health.note_sensor(kind)
        if observation["synchronization_status"] != "COMPLETE":
            self._event(
                "frame_incomplete", {"frame": frame, "missing": observation["missing_sensors"]}
            )
        return {
            "observation": observation,
            "telemetry": telemetry,
            "sensors": self.sensor_status(),
        }

    def _collect_measurements(self, frame: int, timeout_s: float) -> None:
        adapter = self.connection.adapter
        deadline = time.time() + max(0.05, float(timeout_s))
        have_camera = self.camera is None
        have_lidar = self.lidar is None
        while True:
            if self.camera is not None:
                for raw in adapter.drain_measurements(self.camera.sensor_id):
                    self._last_raw["camera"] = raw
                    self.sync.ingress(
                        "camera",
                        {
                            "frame": int(getattr(raw, "frame", -1)),
                            "timestamp": float(getattr(raw, "timestamp", 0.0)),
                            "sensor_id": self.camera.sensor_id,
                        },
                    )
                have_camera = have_camera or self._has_frame("camera", frame)
            if self.lidar is not None:
                for raw in adapter.drain_measurements(self.lidar.sensor_id):
                    self._last_raw["lidar"] = raw
                    self.sync.ingress(
                        "lidar",
                        {
                            "frame": int(getattr(raw, "frame", -1)),
                            "timestamp": float(getattr(raw, "timestamp", 0.0)),
                            "sensor_id": self.lidar.sensor_id,
                        },
                    )
                have_lidar = have_lidar or self._has_frame("lidar", frame)
            if have_camera and have_lidar:
                return
            if time.time() >= deadline:
                return
            time.sleep(0.005)

    def _has_frame(self, kind: str, frame: int) -> bool:
        buffer = self.sync._camera if kind == "camera" else self.sync._lidar
        return frame in buffer

    def collect(self, count: int, timeout_s: float = 2.0) -> list[dict]:
        results = []
        for _ in range(max(0, int(count))):
            results.append(self.tick(timeout_s=timeout_s))
        return results

    # ----------------------------------------------------------- read access
    def capture_camera(self) -> dict | None:
        """Decoded frame (with raw RGB) for evidence export; never synthetic."""
        if self.camera is None:
            return None
        raw = self._last_raw.get("camera")
        if raw is None:
            raw = self.connection.adapter.latest_measurement(self.camera.sensor_id)
        return self.camera.decode(raw) if raw is not None else None

    def capture_lidar(self) -> dict | None:
        if self.lidar is None:
            return None
        raw = self._last_raw.get("lidar")
        if raw is None:
            raw = self.connection.adapter.latest_measurement(self.lidar.sensor_id)
        return self.lidar.decode(raw) if raw is not None else None

    def latest_camera(self) -> dict | None:
        return _public(self.capture_camera())

    def latest_lidar(self) -> dict | None:
        return _public(self.capture_lidar())

    def latest_synchronized(self) -> dict:
        if not self.frames:
            return {
                "session_id": self.session_id,
                "synchronization_status": "NO_FRAMES",
                "missing_sensors": ["camera", "lidar"],
            }
        return dict(self.frames[-1])

    def sensor_status(self) -> dict:
        sensors = []
        if self.camera is not None:
            item = self.camera.describe()
            item.update(self._queue_meta(self.camera.sensor_id))
            sensors.append(item)
        if self.lidar is not None:
            item = self.lidar.describe()
            item.update(self._queue_meta(self.lidar.sensor_id))
            sensors.append(item)
        return {"session_id": self.session_id, "sensors": sensors}

    def _queue_meta(self, sensor_id: str) -> dict:
        adapter = self.connection.adapter
        for item in adapter.sensor_status():
            if item.get("sensor_id") == sensor_id:
                return {
                    "attached": item.get("attached"),
                    "queued": item.get("queued"),
                    "dropped_bounded": item.get("dropped_bounded"),
                }
        return {"attached": False, "queued": 0, "dropped_bounded": False}

    def status(self) -> dict:
        connection_status = self.connection.status()
        return {
            "session_id": self.session_id,
            "state": self.state,
            "reason": self.reason,
            "started_at": self.started_at,
            "config": self.config.to_public_dict(),
            "connection": connection_status,
            "vehicle": self.vehicle.describe() if self.vehicle and self.vehicle.actor_id else None,
            "sensors": self.sensor_status()["sensors"],
            "synchronization": self.sync.snapshot() if self.sync else None,
            "health": self.health.check(self.connection.connected),
            "frames_recorded": len(self.frames),
            "collisions": self.collisions,
            "lane_invasions": self.lane_invasions,
            "last_observation": self.latest_synchronized() if self.frames else None,
            "simulation_only": True,
            "real_vehicle_control": False,
        }

    def telemetry_tail(self, limit: int = 50) -> list[dict]:
        return list(self.telemetry)[-max(0, int(limit)) :]

    def events_tail(self, limit: int = 100) -> list[dict]:
        return list(self.events)[-max(0, int(limit)) :]

    def _event(self, name: str, payload: dict) -> None:
        self.events.append(
            {
                "session_id": self.session_id,
                "event": name,
                "at": round(time.time(), 3),
                **payload,
            }
        )


def _public(payload: dict | None) -> dict | None:
    if payload is None:
        return None
    return {key: value for key, value in payload.items() if not key.startswith("_")}
