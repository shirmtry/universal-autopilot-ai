"""V3.1 CARLA live-validation tests.

Fixture tests exercise the real control flow against a fake ``carla`` module.
They are clearly not live CARLA runs; live tests live in ``test_carla_live.py``
and are skipped unless an actual server is reachable.
"""

from __future__ import annotations

import contextlib
import importlib.util
import struct
import sys
import types
import zipfile

import pytest

from simulation.carla import (  # noqa: F401 - package surface
    CarlaConfig,
    CarlaSafetyBridge,
    CarlaService,
    CarlaSessionManager,
    CarlaVehicleControlAdapter,
    EvidenceWriter,
    SensorSynchronizationManager,
    scenario_specs,
    verify_v3_1_evidence,
)
from simulation.carla.control import ControlCommand
from simulation.carla.decode import (
    MeasurementError,
    bgra_to_rgb,
    decode_lidar,
    encode_png,
    write_npz,
    write_ply,
)
from simulation.carla.perception import CameraFrameProvider, GroundTruthEvaluator
from simulation.carla.processing import (
    apply_transform,
    build_intrinsics,
    project_to_pixel,
    rotate_yaw,
    unreal_to_internal,
)

CAM_W, CAM_H = 640, 360
LIDAR_POINTS = [
    (5.0, 0.0, 0.0, 0.5),
    (6.0, 1.0, -0.2, 0.4),
    (7.0, -1.0, 0.3, 0.3),
    (8.0, 2.0, 0.1, 0.2),
]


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


class FakeImage:
    def __init__(self, frame, timestamp):
        self.frame = frame
        self.timestamp = timestamp
        self.width = CAM_W
        self.height = CAM_H
        self.raw_data = bytes([10, 20, 30, 255]) * (CAM_W * CAM_H)


class FakeLidar:
    def __init__(self, frame, timestamp):
        self.frame = frame
        self.timestamp = timestamp
        self.raw_data = b"".join(struct.pack("<ffff", *point) for point in LIDAR_POINTS)
        self.horizontal_angle = 0.0


class FakeVehicleControl:
    def __init__(self, **kwargs):
        self.__dict__.update(kwargs)


class FakeActor:
    def __init__(self, actor_id, blueprint_id):
        self.id = actor_id
        self.blueprint_id = blueprint_id
        self.destroyed = False
        self._listener = None
        self.controls: list[FakeVehicleControl] = []

    def get_transform(self):
        return FakeTransform(FakeLocation(3.0, 4.0, 0.5), FakeRotation(90.0))

    def get_velocity(self):
        return FakeVelocity(3.0, 4.0, 0.0)

    def listen(self, callback):
        self._listener = callback

    def emit(self, data):
        if self._listener:
            self._listener(data)

    def apply_control(self, control):
        self.controls.append(control)

    def destroy(self):
        self.destroyed = True


class FakeMap:
    def __init__(self):
        self.name = "Carla/Maps/Town10HD"

    def get_spawn_points(self):
        return [FakeTransform(FakeLocation(1.0 + i, 2.0, 0.2)) for i in range(3)]


class FakeWorld:
    def __init__(self):
        self.settings = FakeSettings()
        self.actors: list[FakeActor] = []
        self._next_id = 100
        self._frame = 40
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
        self._frame += 1
        for actor in self.get_actors():
            if actor.blueprint_id == "sensor.camera.rgb":
                actor.emit(FakeImage(self._frame, self._frame * 0.05))
            elif actor.blueprint_id == "sensor.lidar.ray_cast":
                actor.emit(FakeLidar(self._frame, self._frame * 0.05))
        return FakeFrame(self._frame)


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


def _fake_spec(_name):
    return object()


def _fake_socket(address, timeout=None):  # noqa: ARG001
    return contextlib.nullcontext()


def _install_fake_carla(monkeypatch, server_version="1.0.0"):
    client = FakeClient("127.0.0.1", 2000, server_version=server_version)
    module = types.SimpleNamespace(
        Client=lambda host, port: client,
        Transform=FakeTransform,
        Location=FakeLocation,
        Rotation=FakeRotation,
        WeatherParameters=lambda **kwargs: kwargs,
        VehicleControl=FakeVehicleControl,
    )
    monkeypatch.setitem(sys.modules, "carla", module)
    monkeypatch.setattr(importlib.util, "find_spec", _fake_spec)
    monkeypatch.setattr("simulation.carla_adapter.adapter.socket.create_connection", _fake_socket)
    monkeypatch.setattr("simulation.carla.lifecycle.socket.create_connection", _fake_socket)
    return client


@pytest.fixture(autouse=True)
def _clean_carla_env(monkeypatch):
    for name in (
        "UAA_CARLA_LIVE",
        "UAA_CARLA_HOST_OK",
        "CARLA_APPROVED_HOSTS",
        "CARLA_SENSOR_CONFIG",
    ):
        monkeypatch.delenv(name, raising=False)


def _live_env(monkeypatch):
    monkeypatch.setenv("UAA_CARLA_LIVE", "1")
    monkeypatch.setenv("UAA_CARLA_HOST_OK", "true")


def _config(**overrides):
    values = {
        "CARLA_HOST": "127.0.0.1",
        "CARLA_RPC_PORT": "2000",
        "CARLA_TIMEOUT": "2.0",
        "CARLA_VERSION": "1.0",
        "CARLA_FIXED_DELTA": "0.05",
        "CARLA_MAP": "Town01",
        "CARLA_RENDER_MODE": "normal",
        "CARLA_PROFILE": "LOW",
    }
    values.update(overrides)
    return CarlaConfig.from_values(values)


# ------------------------------------------------------------------- config
def test_profiles_and_env_overrides(monkeypatch):
    low = CarlaConfig.from_values({"CARLA_PROFILE": "LOW"})
    high = CarlaConfig.from_values({"CARLA_PROFILE": "HIGH"})
    assert low.camera_spec()["width"] == 640
    assert high.lidar_spec()["channels"] == 64
    assert low.to_public_dict()["real_vehicle_control"] is False
    monkeypatch.setenv("CARLA_HOST", "127.0.0.1")
    assert CarlaConfig.from_env().host == "127.0.0.1"


def test_flat_yaml_config(tmp_path):
    path = tmp_path / "config.yaml"
    path.write_text("CARLA_PROFILE: LOW\nCARLA_MAP: Town01\n# comment\n", encoding="utf-8")
    config = CarlaConfig.from_yaml(path)
    assert config.profile == "LOW"
    assert config.map_name == "Town01"


# ------------------------------------------------------------------- decode
def test_bgra_to_rgb_validates_length():
    rgb = bgra_to_rgb(bytes([1, 2, 3, 255]) * 4, 2, 2)
    assert rgb == bytes([3, 2, 1]) * 4
    with pytest.raises(MeasurementError):
        bgra_to_rgb(b"\x00" * 3, 1, 1)


def test_png_is_real_png():
    png = encode_png(2, 2, bytes([255, 0, 0]) * 4)
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert b"IHDR" in png


def test_lidar_decode_and_exports(tmp_path):
    raw = b"".join(struct.pack("<ffff", *point) for point in LIDAR_POINTS)
    points = decode_lidar(raw)
    assert points[0] == pytest.approx(LIDAR_POINTS[0])
    with pytest.raises(MeasurementError):
        decode_lidar(raw[:-1])
    ply = tmp_path / "cloud.ply"
    write_ply(ply, points)
    assert "element vertex 4" in ply.read_text(encoding="utf-8")
    npz = tmp_path / "cloud.npz"
    write_npz(npz, points)
    with zipfile.ZipFile(npz) as archive:
        assert "points.npy" in archive.namelist()


# -------------------------------------------------------------- processing
def test_coordinate_conversions_are_documented_and_numeric():
    assert unreal_to_internal((1.0, 2.0, 3.0)) == (1.0, -2.0, 3.0)
    assert rotate_yaw((1.0, 0.0, 0.0), 90.0) == pytest.approx((0.0, 1.0, 0.0))
    assert apply_transform((1.0, 0.0, 0.0), (1.0, 0.0, 0.0), 90.0) == pytest.approx((1.0, 1.0, 0.0))
    intrinsics = build_intrinsics(640, 360, 90.0)
    assert intrinsics["cx"] == 320.0
    assert project_to_pixel((10.0, 0.0, 0.0), intrinsics)["u"] == pytest.approx(320.0)
    assert project_to_pixel((-1.0, 0.0, 0.0), intrinsics) is None


# ------------------------------------------------------------------- sync
def test_sync_manager_matches_frame_ids():
    sync = SensorSynchronizationManager(tolerance_s=0.02, session_id="s1")
    sync.ingress("camera", {"frame": 7, "timestamp": 0.35, "sensor_id": "cam"})
    sync.ingress("lidar", {"frame": 7, "timestamp": 0.351, "sensor_id": "lidar"})
    result = sync.resolve(7, 0.35)
    assert result["synchronization_status"] == "COMPLETE"
    assert result["camera_frame"] == result["lidar_frame"] == 7
    assert result["stale_substitution"] is False
    assert sync.resolve(8, 0.40)["missing_sensors"] == ["camera", "lidar"]
    assert sync.stats.matched == 1
    assert sync.stats.incomplete == 1


def test_sync_manager_rejects_duplicates_and_marks_out_of_order():
    sync = SensorSynchronizationManager(session_id="s2")
    assert sync.ingress("camera", {"frame": 3, "timestamp": 0.1})["accepted"] is True
    assert sync.ingress("camera", {"frame": 3, "timestamp": 0.1})["accepted"] is False
    assert sync.stats.duplicates == 1
    sync.resolve(5, 0.2)
    sync.ingress("lidar", {"frame": 4, "timestamp": 0.15})
    assert sync.stats.out_of_order == 1


def test_sync_tolerance_flags_late_measurements():
    sync = SensorSynchronizationManager(tolerance_s=0.01, session_id="s3")
    sync.ingress("camera", {"frame": 2, "timestamp": 0.10})
    sync.ingress("lidar", {"frame": 2, "timestamp": 0.30})
    result = sync.resolve(2, 0.10)
    assert result["time_delta"] == pytest.approx(0.2)
    assert sync.stats.late == 1


# --------------------------------------------------------- session fixture
def test_live_session_flow_against_fake_carla(monkeypatch, tmp_path):
    _install_fake_carla(monkeypatch)
    _live_env(monkeypatch)
    session = CarlaSessionManager(config=_config())
    status = session.start(vehicle_profile_id="veh_sedan")
    assert status["state"] == "RUNNING"
    assert status["connection"]["connected"] is True
    assert status["connection"]["synchronous_mode"] is True
    ego = status["vehicle"]
    assert ego["role_name"] == "hero"
    assert len(status["sensors"]) == 2

    outcomes = session.collect(3)
    for outcome in outcomes:
        assert outcome["observation"]["synchronization_status"] == "COMPLETE"
        assert outcome["observation"]["camera_frame"] == outcome["observation"]["lidar_frame"]
        assert outcome["telemetry"]["speed_mps"] == pytest.approx(5.0)

    camera = session.latest_camera()
    assert camera["width"] == CAM_W and camera["height"] == CAM_H
    assert camera["data_source"] == "carla_live"
    assert "_rgb" not in camera

    lidar = session.latest_lidar()
    assert lidar["point_count"] == len(LIDAR_POINTS)
    assert lidar["label"] == "CARLA SIMULATED LIDAR MEASUREMENT"

    writer = EvidenceWriter(tmp_path / "runs")
    writer.start(session)
    frame = session.capture_camera()
    cloud = session.capture_lidar()
    assert writer.save_camera(session.camera, frame)
    assert writer.save_lidar(session.lidar, cloud)["point_count"] == len(LIDAR_POINTS)
    writer.record_observation(outcomes[-1]["observation"])
    writer.record_telemetry(outcomes[-1]["telemetry"])
    manifest = writer.finalize({"frames": 3}, {"status": "PASS", "run_id": writer.run_id})
    assert verify_v3_1_evidence(writer.run_dir)["valid"] is True
    assert manifest["manifest"]["schema"] == "V3_1_EVIDENCE"
    assert any(entry["name"].startswith("camera/") for entry in manifest["manifest"]["files"])

    stopped = session.stop()
    assert stopped["cleanup"]["sensors"] == 2
    assert stopped["cleanup"]["actors"] == 1
    assert session.state == "STOPPED"


def test_session_refuses_without_live_opt_in(monkeypatch):
    _install_fake_carla(monkeypatch)
    session = CarlaSessionManager(config=_config())
    with pytest.raises(Exception, match="UAA_CARLA_LIVE"):
        session.start()


def test_session_tick_requires_running(monkeypatch):
    _install_fake_carla(monkeypatch)
    session = CarlaSessionManager(config=_config())
    with pytest.raises(RuntimeError, match="IDLE"):
        session.tick()


# ------------------------------------------------------------------ control
def test_control_requires_running_session(monkeypatch):
    _install_fake_carla(monkeypatch)
    _live_env(monkeypatch)
    session = CarlaSessionManager(config=_config())
    session.start()
    control = CarlaVehicleControlAdapter(session.connection, session, mode="TRAFFIC_MANAGER")
    refused = control.apply(ControlCommand(throttle=0.3, source="project_ai"))
    assert refused["accepted"] is False
    assert "traffic_manager_baseline_active" in refused["reason"]

    control.set_mode("PROJECT_AI")
    accepted = control.apply(ControlCommand(throttle=0.3, steer=-0.1, source="project_ai"))
    assert accepted["accepted"] is True
    assert control.commands_sent == 1
    actor = session.connection.adapter._find_actor(session.vehicle.actor_id)
    assert actor.controls[-1].throttle == pytest.approx(0.3)

    clamped = control.apply(ControlCommand(throttle=1.5))
    assert clamped["accepted"] is False
    stale = control.apply(ControlCommand(issued_at=0.0, ttl_s=0.01))
    assert stale["accepted"] is False
    assert control.stale_rejected >= 1

    stop = control.emergency_stop("unit-test")
    assert stop["latched"] is True
    assert actor.controls[-1].brake == pytest.approx(1.0)
    assert control.apply(ControlCommand(throttle=0.1))["accepted"] is False


def test_control_refuses_after_session_stop(monkeypatch):
    _install_fake_carla(monkeypatch)
    _live_env(monkeypatch)
    session = CarlaSessionManager(config=_config())
    session.start()
    control = CarlaVehicleControlAdapter(session.connection, session, mode="PROJECT_AI")
    session.stop()
    refused = control.apply(ControlCommand(throttle=0.2))
    assert refused["accepted"] is False


# ------------------------------------------------------------------- safety
def test_safety_bridge_covers_declared_triggers(monkeypatch):
    _install_fake_carla(monkeypatch)
    _live_env(monkeypatch)
    session = CarlaSessionManager(config=_config())
    session.start()
    control = CarlaVehicleControlAdapter(session.connection, session, mode="PROJECT_AI")
    safety = CarlaSafetyBridge(session, control)

    assert safety.evaluate(emergency=True)["action"] == "STOP"

    session.collisions = 1
    decision = safety.evaluate()
    codes = {trigger["code"] for trigger in decision["triggers"]}
    assert "COLLISION" in codes and decision["action"] == "STOP"
    safety.acknowledge()

    session.lane_invasions = 1
    decision = safety.evaluate()
    assert decision["action"] == "STOP"
    safety.acknowledge()

    session.collisions = 0
    session.lane_invasions = 0
    decision = safety.evaluate(
        {"missing_sensors": ["camera"], "simulation_frame": 1}, {"mode": "TRAFFIC_MANAGER"}
    )
    assert decision["action"] == "PAUSE"
    assert {t["code"] for t in decision["triggers"]} == {"CAMERA_FRAME_MISSING"}

    decision = safety.evaluate({"missing_sensors": ["lidar"]}, {"mode": "TRAFFIC_MANAGER"})
    assert decision["action"] == "PAUSE"

    decision = safety.evaluate(None, {"mode": "PROJECT_AI", "last_command": None})
    assert decision["action"] == "STOP"

    decision = safety.evaluate(
        None, {"mode": "PROJECT_AI", "last_command": {"issued_at": 0.0, "ttl_s": 0.1}}
    )
    assert "COMMAND_TIMEOUT" in {t["code"] for t in decision["triggers"]}

    decision = safety.evaluate(None, {"last_rejection": "steer outside range"})
    assert decision["action"] == "PAUSE"

    session.telemetry.append({"speed_mps": 999.0})
    decision = safety.evaluate(None, {"mode": "TRAFFIC_MANAGER"})
    assert "OVERSPEED" in {t["code"] for t in decision["triggers"]}

    session.pause()
    assert safety.evaluate(None, {"mode": "TRAFFIC_MANAGER"})["action"] == "PAUSE"
    session.stop()


def test_safety_enforce_applies_brake(monkeypatch):
    _install_fake_carla(monkeypatch)
    _live_env(monkeypatch)
    session = CarlaSessionManager(config=_config())
    session.start()
    control = CarlaVehicleControlAdapter(session.connection, session, mode="PROJECT_AI")
    safety = CarlaSafetyBridge(session, control)
    applied = safety.enforce({"action": "STOP", "triggers": [{"code": "COLLISION"}]})
    assert applied["applied"] is True
    assert control.emergency_latched is True


# ---------------------------------------------------------------- evidence
def test_evidence_detects_tampering(tmp_path):
    run_dir = tmp_path / "run_x"
    run_dir.mkdir()
    for name in (
        "run.json",
        "world.json",
        "vehicle.json",
        "sensor_config.json",
        "telemetry.jsonl",
        "events.jsonl",
        "metrics.json",
        "validation_report.json",
    ):
        (run_dir / name).write_text("{}", encoding="utf-8")
    writer = EvidenceWriter(tmp_path, run_id="run_x")
    manifest = writer.finalize({"x": 1}, {"status": "PASS"})
    assert manifest["manifest"]["total_bytes"] > 0
    assert verify_v3_1_evidence(run_dir)["valid"] is True
    (run_dir / "metrics.json").write_text('{"x": 2}', encoding="utf-8")
    result = verify_v3_1_evidence(run_dir)
    assert result["valid"] is False
    assert any("sha256 mismatch" in error for error in result["errors"])


# --------------------------------------------------------------- perception
def test_perception_reports_not_installed():
    provider = CameraFrameProvider()
    described = provider.describe()
    assert described["model_status"] == "NOT_INSTALLED"
    result = provider.infer({"frame": 1, "_rgb": b"\x00" * 3})
    assert result["detections"] == []
    assert result["model_status"] == "NOT_INSTALLED"
    with pytest.raises(ValueError):
        provider.infer({"frame": 1, "_rgb": b"", "ground_truth": [{"bbox": [0, 0, 1, 1]}]})
    with pytest.raises(MeasurementError):
        provider.infer({"frame": 1})


def test_ground_truth_evaluator_is_separate():
    evaluator = GroundTruthEvaluator()
    scores = evaluator.evaluate(
        [{"bbox": [0, 0, 10, 10]}], [{"bbox": [0, 0, 10, 10]}], iou_threshold=0.5
    )
    assert scores == {
        "matched": 1,
        "detections": 1,
        "ground_truth": 1,
        "precision": 1.0,
        "recall": 1.0,
        "f1": 1.0,
        "iou_threshold": 0.5,
    }


# ---------------------------------------------------------------- scenarios
def test_scenario_catalogue_is_versioned():
    specs = scenario_specs()
    assert len(specs) == 10
    ids = [spec["id"] for spec in specs]
    assert ids[0] == "SCN_01_BASIC_SPAWN"
    assert ids[-1] == "SCN_10_CLEANUP"
    assert len(set(ids)) == 10
    assert all(spec["version"] == "1.0" for spec in specs)
    assert all(spec["requires_live"] is True for spec in specs)


# ----------------------------------------------------------------- service
def test_service_reports_blocked_without_gate(monkeypatch, tmp_path):
    service = CarlaService(
        config=_config(),
        report_path=tmp_path / "missing-report.json",
        evidence_dir=tmp_path / "runs",
    )
    status = service.status()
    assert status["hardware_gate"]["allowed"] is False
    assert status["live_enabled"] is False
    assert status["simulation_only"] is True
    with pytest.raises(Exception, match="blocked"):
        service.connect()
    with pytest.raises(Exception, match="blocked"):
        service.start_session({})


def test_service_requires_live_flag_even_with_gate(monkeypatch, tmp_path):
    monkeypatch.setenv("UAA_CARLA_HOST_OK", "true")
    _install_fake_carla(monkeypatch)
    service = CarlaService(
        config=_config(),
        report_path=tmp_path / "missing-report.json",
        evidence_dir=tmp_path / "runs",
    )
    with pytest.raises(Exception, match="UAA_CARLA_LIVE"):
        service.connect()


def test_service_end_to_end_validation_fixture(monkeypatch, tmp_path):
    _install_fake_carla(monkeypatch)
    _live_env(monkeypatch)
    service = CarlaService(
        config=_config(),
        report_path=tmp_path / "missing-report.json",
        evidence_dir=tmp_path / "runs",
    )
    connected = service.connect()
    assert connected["status"]["connected"] is True
    assert connected["versions"]["server_version"] == "1.0.0"

    session = service.start_session({"spawn_index": 1, "control_mode": "PROJECT_AI"})
    session_id = session["session_id"]
    assert session["state"] == "RUNNING"
    assert service.session(session_id)["vehicle"]["spawn_index"] == 1
    assert len(service.sensors(session_id)["sensors"]) == 2
    outcome = service.get_session(session_id).tick()
    assert outcome["observation"]["synchronization_status"] == "COMPLETE"
    assert service.camera_latest(session_id)["data_source"] == "carla_live"
    assert service.lidar_latest(session_id)["label"] == "CARLA SIMULATED LIDAR MEASUREMENT"
    assert service.synchronization(session_id)["latest"]["synchronization_status"] == "COMPLETE"
    stopped = service.stop_session(session_id)
    assert stopped["cleanup"]["sensors"] == 2

    run = service.run_validation({"frames": 3, "profile": "LOW", "map": "Town01"})
    assert run["frames_collected"] == 3
    assert run["report"]["status"] == "PASS"
    assert run["evidence"]["verification"]["valid"] is True
    assert run["metrics"]["synchronization"]["matched"] == 3
    assert run["metrics"]["camera_frames_saved"] == 3
    assert run["metrics"]["lidar_sweeps_exported"] == 3
    assert run["metrics"]["data_source"] == "carla_live"

    report = service.validation(run["run_id"])
    assert report["scenario"]["id"] == "SCN_06_SYNCHRONIZED_FRAMES"
    evidence = service.evidence(run["run_id"])
    assert evidence["verification"]["valid"] is True
    runs = service.list_runs()["runs"]
    assert runs and runs[0]["run_id"] == run["run_id"]
    assert runs[0]["data_source"] == "carla_live"
    service.disconnect()


def test_service_unknown_ids_raise(monkeypatch, tmp_path):
    _install_fake_carla(monkeypatch)
    _live_env(monkeypatch)
    service = CarlaService(
        config=_config(),
        report_path=tmp_path / "missing-report.json",
        evidence_dir=tmp_path / "runs",
    )
    with pytest.raises(KeyError):
        service.session("nope")
    with pytest.raises(KeyError):
        service.validation("nope")
    with pytest.raises(KeyError):
        service.evidence("nope")
