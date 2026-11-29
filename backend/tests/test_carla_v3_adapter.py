"""Contract and fixture tests for the CARLA 1.0 V3 adapter.

These tests exercise the adapter's real control flow (version gate, synchronous
mode, spawning, sensor attachment, bounded queues, cleanup) against a fake
``carla`` module. They do not represent a live CARLA run; live runs are opt-in in
``test_adapters.py`` and are skipped without a compatible host.
"""

from __future__ import annotations

import contextlib
import importlib.util
import sys
import types

import pytest

from simulation.carla_adapter import adapter as carla_module


def _fake_spec(_name: str):
    return object()


def _fake_socket(address, timeout=None):  # noqa: ARG001
    return contextlib.nullcontext()


# --------------------------------------------------------------------- fakes
class FakeLocation:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x, self.y, self.z = float(x), float(y), float(z)


class FakeRotation:
    def __init__(self, yaw=0.0):
        self.yaw = float(yaw)


class FakeTransform:
    def __init__(self, location=None, rotation=None):
        self.location = location if isinstance(location, FakeLocation) else FakeLocation()
        self.rotation = rotation or FakeRotation()


class FakeVelocity:
    def __init__(self, x=1.0, y=0.0, z=0.0):
        self.x, self.y, self.z = x, y, z


class FakeSettings:
    def __init__(self):
        self.synchronous_mode = False
        self.fixed_delta_seconds = 0.0
        self.no_rendering_mode = False


class FakeFrame:
    def __init__(self, frame):
        self.frame = frame


class FakeBlueprint:
    def __init__(self, bp_id):
        self.id = bp_id
        self.attributes: dict[str, str] = {}

    def set_attribute(self, key, value):
        self.attributes[key] = value


class FakeBlueprintLibrary:
    def __init__(self):
        self._bps = {
            "vehicle.tesla.model3": FakeBlueprint("vehicle.tesla.model3"),
            "sensor.camera.rgb": FakeBlueprint("sensor.camera.rgb"),
            "sensor.lidar.ray_cast": FakeBlueprint("sensor.lidar.ray_cast"),
        }

    def filter(self, pattern):
        prefix = pattern.rstrip("*")
        return [bp for bp_id, bp in self._bps.items() if bp_id.startswith(prefix)]

    def find(self, bp_id):
        return self._bps.get(bp_id)


class FakeActor:
    def __init__(self, actor_id, blueprint_id):
        self.id = actor_id
        self.blueprint_id = blueprint_id
        self.destroyed = False
        self._listener = None

    def get_transform(self):
        return FakeTransform(FakeLocation(3.0, 4.0, 0.5), FakeRotation(90.0))

    def get_velocity(self):
        return FakeVelocity(3.0, 4.0, 0.0)

    def listen(self, callback):
        self._listener = callback

    def emit(self, data):
        if self._listener:
            self._listener(data)

    def destroy(self):
        self.destroyed = True


class FakeMap:
    def __init__(self):
        self.name = "Carla/Maps/Town10HD"

    def get_spawn_points(self):
        return [FakeTransform(FakeLocation(1.0, 2.0, 0.2)) for _ in range(3)]


class FakeWorld:
    def __init__(self):
        self.settings = FakeSettings()
        self.actors: list[FakeActor] = []
        self._next_id = 100
        self.weather = None

    def get_map(self):
        return FakeMap()

    def get_blueprint_library(self):
        return FakeBlueprintLibrary()

    def get_settings(self):
        return self.settings

    def apply_settings(self, settings):
        self.settings = settings

    def set_weather(self, params):
        self.weather = params

    def get_actors(self):
        return [a for a in self.actors if not a.destroyed]

    def spawn_actor(self, blueprint, transform, attach_to=None):
        self._next_id += 1
        actor = FakeActor(self._next_id, getattr(blueprint, "id", "unknown"))
        self.actors.append(actor)
        return actor

    def tick(self, wait=None):  # noqa: ARG002
        return FakeFrame(42)


class FakeTrafficManager:
    def __init__(self):
        self.synchronous = None

    def set_synchronous_mode(self, value):
        self.synchronous = value


class FakeClient:
    def __init__(self, host, port, server_version="1.0.0"):
        self.host, self.port = host, port
        self.timeout = None
        self._world = FakeWorld()
        self._server_version = server_version
        self._tm = FakeTrafficManager()

    def set_timeout(self, timeout):
        self.timeout = timeout

    def get_world(self):
        return self._world

    def get_client_version(self):
        return "1.0.0"

    def get_server_version(self):
        return self._server_version

    def get_available_maps(self):
        return ["/Game/Carla/Maps/Town10HD", "/Game/Carla/Maps/Town01"]

    def get_trafficmanager(self):
        return self._tm


def _install_fake_carla(monkeypatch, server_version="1.0.0"):
    client = FakeClient("127.0.0.1", 2000, server_version=server_version)
    module = types.SimpleNamespace(
        Client=lambda host, port: client,
        Transform=FakeTransform,
        Location=FakeLocation,
        Rotation=FakeRotation,
        WeatherParameters=lambda **kwargs: kwargs,
    )
    monkeypatch.setitem(sys.modules, "carla", module)
    monkeypatch.setattr(importlib.util, "find_spec", _fake_spec)
    monkeypatch.setattr(carla_module.socket, "create_connection", _fake_socket)
    return client


@pytest.fixture(autouse=True)
def _host_flag(monkeypatch):
    monkeypatch.setenv("UAA_CARLA_HOST_OK", "true")


def test_connect_reports_versions_and_map(monkeypatch):
    _install_fake_carla(monkeypatch)
    adapter = carla_module.CarlaV3Adapter(host="127.0.0.1", port=2000)
    status = adapter.connect(expected_version="1.0")
    assert status["connected"] is True
    assert status["server_version"] == "1.0.0"
    assert status["client_version"] == "1.0.0"
    assert status["map"] == "Carla/Maps/Town10HD"
    assert status["simulation_only"] is True
    assert status["real_vehicle_control"] is False


def test_version_mismatch_is_rejected(monkeypatch):
    _install_fake_carla(monkeypatch, server_version="0.9.15")
    adapter = carla_module.CarlaV3Adapter()
    with pytest.raises(carla_module.CarlaVersionMismatch):
        adapter.connect(expected_version="1.0")
    assert adapter.status()["connected"] is False


def test_connect_raises_when_probe_unavailable(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)
    adapter = carla_module.CarlaV3Adapter()
    with pytest.raises(RuntimeError, match="CARLA unavailable"):
        adapter.connect()


def test_synchronous_mode_ownership(monkeypatch):
    _install_fake_carla(monkeypatch)
    adapter = carla_module.CarlaV3Adapter()
    adapter.connect()
    status = adapter.set_synchronous(True, fixed_delta_s=0.05)
    assert status["synchronous_mode"] is True
    assert status["fixed_delta_s"] == 0.05
    assert status["owns_world_settings"] is True
    assert adapter.tick() == 42


def test_spawn_sensor_attach_and_bounded_queue(monkeypatch):
    _install_fake_carla(monkeypatch)
    adapter = carla_module.CarlaV3Adapter()
    adapter.connect()
    vehicle = adapter.spawn_vehicle("vehicle.tesla.model3", spawn_index=1)
    assert vehicle["blueprint_id"] == "vehicle.tesla.model3"
    state = adapter.vehicle_state(vehicle["actor_id"])
    assert state["speed_mps"] == pytest.approx(5.0)

    camera = adapter.attach_camera(vehicle["actor_id"], width=320, height=180)
    sensor = next(s for s in adapter.world.get_actors() if s.id == camera["handle"])
    for frame in range(10):  # exceeds the bounded queue of 4
        sensor.emit(types.SimpleNamespace(frame=frame))
    assert adapter.latest_measurement("camera_rgb_front").frame == 9
    assert len(adapter._measurements[camera["handle"]]) == 4

    lidar = adapter.attach_lidar(vehicle["actor_id"])
    assert lidar["kind"] == "lidar"
    assert len(adapter.sensor_status()) == 2

    destroyed = adapter.cleanup()
    assert destroyed["actors"] == 1
    assert destroyed["sensors"] == 2
    assert adapter.world.get_actors() == []


def test_capabilities_and_blueprints(monkeypatch):
    _install_fake_carla(monkeypatch)
    adapter = carla_module.CarlaV3Adapter()
    adapter.connect()
    maps = adapter.list_maps()
    assert "/Game/Carla/Maps/Town10HD" in maps
    blueprints = adapter.list_vehicle_blueprints()
    assert any(bp["id"] == "vehicle.tesla.model3" for bp in blueprints)
    assert len(adapter.list_spawn_points()) == 3


def test_status_blocked_by_hardware_without_flag(monkeypatch):
    monkeypatch.delenv("UAA_CARLA_HOST_OK", raising=False)
    adapter = carla_module.CarlaV3Adapter()
    assert adapter.status()["support_status"] == "BLOCKED_BY_HARDWARE"
