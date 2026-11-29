"""Orchestration service behind the V3.1 CARLA API.

The service never fabricates a live session. When the hardware gate or the
explicit live flag is absent, mutating live operations raise
``CarlaLiveUnavailable`` and the API answers 409 with the recorded reason.
"""

from __future__ import annotations

import json
import time
from pathlib import Path

from simulation.carla.config import CarlaConfig, live_enabled
from simulation.carla.connection import CarlaConnectionManager
from simulation.carla.control import CarlaVehicleControlAdapter
from simulation.carla.evidence import (
    RUNS_DIR,
    SCHEMA,
    EvidenceWriter,
    verify_v3_1_evidence,
)
from simulation.carla.lifecycle import (
    CarlaLiveUnavailable,
    CarlaServerManager,
    hardware_gate,
)
from simulation.carla.perception import CameraFrameProvider
from simulation.carla.safety_bridge import CarlaSafetyBridge
from simulation.carla.scenarios import get_scenario, scenario_specs
from simulation.carla.session import CarlaSessionManager

REPORT_PATH = Path("reports") / "v3_1" / "environment-report.json"


class CarlaService:
    def __init__(
        self,
        config: CarlaConfig | None = None,
        report_path: str | Path = REPORT_PATH,
        evidence_dir: str | Path = RUNS_DIR,
    ):
        self.config = config or CarlaConfig.from_env()
        self.report_path = Path(report_path)
        self.evidence_dir = Path(evidence_dir)
        self.server = CarlaServerManager(self.config.host, self.config.rpc_port, self.report_path)
        self.connection = CarlaConnectionManager(
            host=self.config.host,
            rpc_port=self.config.rpc_port,
            expected_version=self.config.expected_version,
            timeout_s=self.config.timeout_s,
        )
        self.sessions: dict[str, CarlaSessionManager] = {}
        self.controls: dict[str, CarlaVehicleControlAdapter] = {}
        self.safety: dict[str, CarlaSafetyBridge] = {}
        self.perception = CameraFrameProvider()
        self.last_validation_run: str | None = None

    # --------------------------------------------------------------- status
    def status(self) -> dict:
        gate = hardware_gate(self.report_path)
        return {
            "simulator": "carla",
            "target_version": self.config.expected_version,
            "config": self.config.to_public_dict(),
            "hardware_gate": gate,
            "live_enabled": live_enabled(),
            "server": self.server.detect(),
            "connection": self.connection.status(),
            "sessions": [self.session_summary(item) for item in self.sessions.values()],
            "scenarios": scenario_specs(),
            "perception": self.perception.describe(),
            "simulation_only": True,
            "real_vehicle_control": False,
        }

    def versions(self) -> dict:
        adapter_status = self.connection.status()
        detected = self.server.detect()
        compatible = None
        if adapter_status.get("connected"):
            compatible = bool(
                str(adapter_status.get("server_version", "")).split(".")[:2]
                == str(self.config.expected_version).split(".")[:2]
            )
        return {
            "expected": self.config.expected_version,
            "client_version": adapter_status.get("client_version"),
            "server_version": adapter_status.get("server_version"),
            "client_server_compatible": compatible,
            "package_installed": detected.get("package_installed"),
            "server_reachable": detected.get("server_reachable"),
            "single_generation_only": True,
            "note": "CARLA 1.0 (UE5) and 0.9.x (UE4) packages are never mixed.",
        }

    def maps(self) -> dict:
        adapter = self.connection.require_connected()
        return {"maps": adapter.list_maps(), "current": adapter.state.map_name}

    def vehicles(self) -> dict:
        blueprints = (
            self.connection.require_connected().list_vehicle_blueprints()
            if self.connection.connected
            else []
        )
        return {
            "blueprints": blueprints,
            "ego": [
                session.vehicle.describe()
                for session in self.sessions.values()
                if session.vehicle and session.vehicle.actor_id is not None
            ],
            "simulation_only": True,
        }

    # ------------------------------------------------------------- connection
    def connect(self) -> dict:
        self._require_live_allowed()
        status = self.connection.connect()
        self._event_gate_checked("connect")
        return {"status": status, "versions": self.versions()}

    def disconnect(self) -> dict:
        for session in list(self.sessions.values()):
            if session.state in ("RUNNING", "PAUSED"):
                session.stop()
        self.connection.disconnect()
        return {"status": self.status()}

    # --------------------------------------------------------------- sessions
    def start_session(self, payload: dict | None = None) -> dict:
        self._require_live_allowed()
        payload = payload or {}
        config = self._session_config(payload)
        session = CarlaSessionManager(config=config)
        self.sessions[session.session_id] = session
        session.start(
            vehicle_profile_id=str(payload.get("vehicle_profile_id", "veh_sedan")),
            spawn_index=int(payload.get("spawn_index", 0)),
            blueprint_id=payload.get("blueprint_id"),
            camera_on=bool(payload.get("camera", True)),
            lidar_on=bool(payload.get("lidar", True)),
            spawn_ego=bool(payload.get("spawn_ego", True)),
        )
        self.controls[session.session_id] = CarlaVehicleControlAdapter(
            session.connection, session, mode=str(payload.get("control_mode", "TRAFFIC_MANAGER"))
        )
        self.safety[session.session_id] = CarlaSafetyBridge(
            session, self.controls[session.session_id]
        )
        return self.session_summary(session)

    def get_session(self, session_id: str) -> CarlaSessionManager:
        session = self.sessions.get(session_id)
        if session is None:
            raise KeyError(f"unknown CARLA session '{session_id}'")
        return session

    def session(self, session_id: str) -> dict:
        return self.session_summary(self.get_session(session_id))

    def pause_session(self, session_id: str) -> dict:
        session = self.get_session(session_id)
        session.pause()
        return self.session_summary(session)

    def resume_session(self, session_id: str) -> dict:
        session = self.get_session(session_id)
        session.resume()
        return self.session_summary(session)

    def stop_session(self, session_id: str) -> dict:
        session = self.get_session(session_id)
        result = session.stop()
        self.controls.pop(session_id, None)
        self.safety.pop(session_id, None)
        return {"session_id": session_id, **result}

    def spawn_vehicle(self, session_id: str, payload: dict | None = None) -> dict:
        payload = payload or {}
        session = self.get_session(session_id)
        session.spawn_ego(
            vehicle_profile_id=str(payload.get("vehicle_profile_id", "veh_sedan")),
            spawn_index=int(payload.get("spawn_index", 0)),
            blueprint_id=payload.get("blueprint_id"),
            camera_on=bool(payload.get("camera", True)),
            lidar_on=bool(payload.get("lidar", True)),
        )
        return self.session_summary(session)

    def destroy_vehicle(self, session_id: str) -> dict:
        session = self.get_session(session_id)
        session.destroy_ego()
        return self.session_summary(session)

    # ----------------------------------------------------------------- sensors
    def sensors(self, session_id: str) -> dict:
        return self.get_session(session_id).sensor_status()

    def sensor(self, session_id: str, sensor_id: str) -> dict:
        session = self.get_session(session_id)
        for item in session.sensor_status()["sensors"]:
            if item.get("sensor_id") == sensor_id:
                return item
        raise KeyError(f"unknown sensor '{sensor_id}' in session '{session_id}'")

    def camera_latest(self, session_id: str) -> dict:
        session = self.get_session(session_id)
        payload = session.latest_camera()
        if payload is None:
            raise LookupError("no live camera frame has been received yet")
        return payload

    def lidar_latest(self, session_id: str) -> dict:
        session = self.get_session(session_id)
        payload = session.latest_lidar()
        if payload is None:
            raise LookupError("no live LiDAR sweep has been received yet")
        return payload

    def synchronization(self, session_id: str) -> dict:
        session = self.get_session(session_id)
        return {
            "session_id": session_id,
            "status": session.sync.snapshot() if session.sync else None,
            "latest": session.latest_synchronized(),
        }

    # -------------------------------------------------------------- validation
    def run_validation(self, payload: dict | None = None) -> dict:
        self._require_live_allowed()
        payload = payload or {}
        frames_requested = max(1, min(int(payload.get("frames", 10)), 300))
        scenario = get_scenario(str(payload.get("scenario_id", "SCN_06_SYNCHRONIZED_FRAMES")))
        config = self._session_config(payload)
        session = CarlaSessionManager(config=config)
        self.sessions[session.session_id] = session
        control = CarlaVehicleControlAdapter(
            session.connection, session, mode=str(payload.get("control_mode", "TRAFFIC_MANAGER"))
        )
        safety = CarlaSafetyBridge(session, control)
        self.controls[session.session_id] = control
        self.safety[session.session_id] = safety
        writer = EvidenceWriter(self.evidence_dir)
        decisions: list[dict] = []
        camera_frames = 0
        lidar_sweeps = 0
        started = time.time()
        try:
            session.start(
                vehicle_profile_id=str(payload.get("vehicle_profile_id", "veh_sedan")),
                spawn_index=int(payload.get("spawn_index", 0)),
                blueprint_id=payload.get("blueprint_id"),
            )
            writer.start(session)
            stop_reason = None
            for _ in range(frames_requested):
                outcome = session.tick()
                writer.record_observation(outcome["observation"])
                writer.record_telemetry(outcome["telemetry"])
                camera = session.capture_camera()
                if camera is not None and writer.save_camera(session.camera, camera):
                    camera_frames += 1
                cloud = session.capture_lidar()
                if cloud is not None and writer.save_lidar(session.lidar, cloud):
                    lidar_sweeps += 1
                decision = safety.evaluate(outcome["observation"])
                decisions.append(decision)
                writer.record_event({"event": "safety_decision", **decision})
                if decision["action"] == "STOP":
                    stop_reason = decision["triggers"]
                    safety.enforce(decision)
                    break
            for event in session.events_tail(500):
                writer.record_event(event)
            metrics = self._metrics(session, camera_frames, lidar_sweeps, decisions, stop_reason)
            report = self._validation_report(
                session, scenario, frames_requested, metrics, decisions
            )
            report["run_id"] = writer.run_id
            manifest = writer.finalize(metrics, report)
            verification = verify_v3_1_evidence(writer.run_dir)
        finally:
            session.stop()
            self.controls.pop(session.session_id, None)
            self.safety.pop(session.session_id, None)
        self.last_validation_run = writer.run_id
        return {
            "run_id": writer.run_id,
            "scenario": scenario,
            "frames_requested": frames_requested,
            "frames_collected": len(session.frames),
            "duration_s": round(time.time() - started, 3),
            "metrics": metrics,
            "report": report,
            "evidence": {
                "manifest": manifest["manifest"],
                "verification": verification,
            },
        }

    def validation(self, run_id: str) -> dict:
        path = self.evidence_dir / run_id / "validation_report.json"
        if not path.exists():
            raise KeyError(f"unknown validation run '{run_id}'")
        return json.loads(path.read_text(encoding="utf-8"))

    def evidence(self, run_id: str) -> dict:
        run_dir = self.evidence_dir / run_id
        if not run_dir.exists():
            raise KeyError(f"unknown evidence run '{run_id}'")
        verification = verify_v3_1_evidence(run_dir)
        manifest_path = run_dir / "manifest.json"
        manifest = (
            json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest_path.exists()
            else None
        )
        return {
            "run_id": run_id,
            "schema": SCHEMA,
            "manifest": manifest,
            "verification": verification,
        }

    def list_runs(self) -> dict:
        runs = []
        if self.evidence_dir.exists():
            for run_dir in sorted(self.evidence_dir.iterdir(), reverse=True):
                if not run_dir.is_dir() or not (run_dir / "manifest.json").exists():
                    continue
                report_path = run_dir / "validation_report.json"
                report = (
                    json.loads(report_path.read_text(encoding="utf-8"))
                    if report_path.exists()
                    else {}
                )
                runs.append(
                    {
                        "run_id": run_dir.name,
                        "status": report.get("status"),
                        "scenario": report.get("scenario", {}).get("id"),
                        "data_source": "carla_live",
                        "frames": report.get("frames", {}),
                    }
                )
        return {"runs": runs}

    # ----------------------------------------------------------------- helpers
    def session_summary(self, session: CarlaSessionManager) -> dict:
        payload = session.status()
        control = self.controls.get(session.session_id)
        safety = self.safety.get(session.session_id)
        payload["control"] = control.status() if control else None
        payload["safety"] = safety.last_decision if safety else None
        payload["latest_camera"] = session.latest_camera()
        payload["latest_lidar"] = session.latest_lidar()
        payload["telemetry_tail"] = session.telemetry_tail(30)
        payload["events_tail"] = session.events_tail(50)
        return payload

    def _require_live_allowed(self) -> None:
        gate = hardware_gate(self.report_path)
        if not gate["allowed"]:
            raise CarlaLiveUnavailable(f"Live CARLA is blocked on this host: {gate['reason']}")
        if not live_enabled():
            raise CarlaLiveUnavailable(
                "Live CARLA operations require UAA_CARLA_LIVE=1 (explicit opt-in)."
            )

    def _session_config(self, payload: dict) -> CarlaConfig:
        if not payload.get("profile") and not payload.get("map"):
            return self.config
        values = {
            "CARLA_HOST": self.config.host,
            "CARLA_RPC_PORT": str(self.config.rpc_port),
            "CARLA_TIMEOUT": str(self.config.timeout_s),
            "CARLA_VERSION": self.config.expected_version,
            "CARLA_FIXED_DELTA": str(self.config.fixed_delta_s),
            "CARLA_MAP": str(payload.get("map", self.config.map_name)),
            "CARLA_RENDER_MODE": self.config.render_mode,
            "CARLA_PROFILE": str(payload.get("profile", self.config.profile)),
        }
        return CarlaConfig.from_values(values)

    def _metrics(
        self,
        session: CarlaSessionManager,
        camera_frames: int,
        lidar_sweeps: int,
        decisions: list[dict],
        stop_reason,
    ) -> dict:
        stats = session.sync.stats.to_dict() if session.sync else {}
        return {
            "frames_recorded": len(session.frames),
            "camera_frames_saved": camera_frames,
            "lidar_sweeps_exported": lidar_sweeps,
            "synchronization": stats,
            "collisions": session.collisions,
            "lane_invasions": session.lane_invasions,
            "safety_decisions": {
                "total": len(decisions),
                "stop": sum(1 for d in decisions if d["action"] == "STOP"),
                "pause": sum(1 for d in decisions if d["action"] == "PAUSE"),
                "allow": sum(1 for d in decisions if d["action"] == "ALLOW"),
            },
            "stop_reason": stop_reason,
            "perception": self.perception.describe(),
            "data_source": "carla_live",
            "simulation_only": True,
        }

    def _validation_report(
        self,
        session: CarlaSessionManager,
        scenario: dict,
        frames_requested: int,
        metrics: dict,
        decisions: list[dict],
    ) -> dict:
        sync_stats = metrics["synchronization"]
        checks = [
            {
                "check": "scenario_version",
                "status": "PASS" if scenario.get("version") == "1.0" else "FAIL",
                "detail": scenario.get("version"),
            },
            {
                "check": "frames_collected",
                "status": "PASS" if metrics["frames_recorded"] == frames_requested else "FAIL",
                "detail": f"{metrics['frames_recorded']}/{frames_requested}",
            },
            {
                "check": "camera_frames_saved",
                "status": "PASS" if metrics["camera_frames_saved"] > 0 else "FAIL",
                "detail": metrics["camera_frames_saved"],
            },
            {
                "check": "lidar_sweeps_exported",
                "status": "PASS" if metrics["lidar_sweeps_exported"] > 0 else "FAIL",
                "detail": metrics["lidar_sweeps_exported"],
            },
            {
                "check": "synchronized_by_frame_id",
                "status": "PASS" if sync_stats.get("matched", 0) > 0 else "FAIL",
                "detail": sync_stats,
            },
            {
                "check": "no_stale_substitution",
                "status": "PASS"
                if all(not f.get("stale_substitution") for f in session.frames)
                else "FAIL",
                "detail": "stale substitution disabled by design",
            },
            {
                "check": "safety_monitor_ran",
                "status": "PASS" if decisions else "FAIL",
                "detail": len(decisions),
            },
        ]
        return {
            "run_id": None,
            "schema": SCHEMA,
            "scenario": scenario,
            "session_id": session.session_id,
            "map": session.connection.adapter.state.map_name,
            "checks": checks,
            "status": "PASS" if all(c["status"] == "PASS" for c in checks) else "FAIL",
            "acceptance_level": "LEVEL_1_SOFTWARE_INTEGRATION",
            "data_source": "carla_live",
            "simulation_only": True,
            "real_vehicle_control": False,
            "note": (
                "Results are CARLA simulation evidence only. They do not certify "
                "real-world safety."
            ),
        }

    def _event_gate_checked(self, action: str) -> None:
        gate = hardware_gate(self.report_path)
        self.last_gate = {"action": action, "at": time.time(), **gate}
