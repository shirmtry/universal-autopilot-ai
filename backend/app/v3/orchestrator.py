"""V3 live orchestration: LiDAR-only local sessions with typed evidence.

Every session runs the real local simulator closed loop and adds the V3 sensor,
perception, tracking, fusion-diagnostic and independent safety layers. It writes
a tamper-evident evidence package on finalize. Nothing here can reach a real
vehicle, actuator, CAN bus or ECU.
"""

from __future__ import annotations

import copy
import logging
import threading
import time
from dataclasses import dataclass, field

from backend.app.core.config import Settings
from backend.app.core.errors import bad_request, conflict, not_found
from backend.app.core.ids import new_id, now_iso
from backend.app.models.registry import DEFAULT_RUN_MODEL
from backend.app.simulator.runtime import Overrides, runtime_from_ids
from backend.app.v3.config import SAFETY_BOUNDARY, V3_VERSION
from backend.app.v3.evidence import verify_v3_evidence, write_v3_evidence
from backend.app.v3.pipeline import MAX_STREAM_POINTS, V3PerceptionPipeline
from backend.app.v3.safety import EmergencyStopRecorder, SafetyMonitorV3

logger = logging.getLogger("app.v3.session")

TERMINAL = ("completed", "stopped", "failed")
MAX_EVENTS = 2000
MAX_SESSIONS = 20


@dataclass
class V3Session:
    session_id: str
    run_id: str
    scenario_id: str
    scenario_name: str
    map_id: str
    profile_id: str
    model_id: str
    seed: int
    real_time: bool
    runtime: object
    overrides: Overrides | None = None
    status: str = "running"
    started_at: str = field(default_factory=now_iso)
    finished_at: str | None = None
    paused: threading.Event = field(default_factory=threading.Event)
    stop_event: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None
    finalized: bool = False
    error: str | None = None
    done_reason: str | None = None
    frames_processed: int = 0
    frame_id: int = 0
    clusters_total: int = 0
    points_total: int = 0
    fused_total: int = 0
    precision_sum: float = 0.0
    recall_sum: float = 0.0
    error_sum: float = 0.0
    error_samples: int = 0
    events: list[dict] = field(default_factory=list)
    event_count: int = 0
    events_truncated: bool = False
    summary: dict | None = None
    evidence: dict | None = None
    evidence_error: str | None = None
    latest_simulation: dict = field(default_factory=dict)
    latest_sensors: dict = field(default_factory=dict)
    latest_telemetry: dict = field(default_factory=dict)
    latest_safety: dict = field(default_factory=dict)
    latest_fusion: dict = field(default_factory=dict)
    lock: threading.RLock = field(default_factory=threading.RLock, repr=False)
    pipeline: V3PerceptionPipeline = field(default_factory=V3PerceptionPipeline)
    safety: SafetyMonitorV3 = field(default_factory=SafetyMonitorV3)
    emergency: EmergencyStopRecorder = field(default_factory=EmergencyStopRecorder)


class _V3Worker(threading.Thread):
    def __init__(self, service: "V3SessionService", session: V3Session):
        super().__init__(name=f"v3-{session.session_id}", daemon=True)
        self.service = service
        self.session = session

    def run(self) -> None:
        session = self.session
        runtime = session.runtime
        period = runtime.sim.dt
        try:
            while not session.stop_event.is_set():
                if session.paused.is_set():
                    time.sleep(0.05)
                    continue
                tick_start = time.perf_counter()
                frame = runtime.tick(telemetry_gap_s=period)
                self.service._on_frame(session, frame)
                if runtime.done:
                    break
                if session.real_time:
                    elapsed = time.perf_counter() - tick_start
                    time.sleep(max(0.0, period - elapsed))
        except Exception as exc:  # noqa: BLE001 - surface session failure honestly
            logger.exception("v3_session_failed", extra={"session_id": session.session_id})
            session.error = str(exc)
            session.status = "failed"
        finally:
            self.service._finalize(session)


class V3SessionService:
    def __init__(self, settings: Settings, stream_manager=None):
        self.settings = settings
        self.streams = stream_manager
        self._lock = threading.RLock()
        self._active: V3Session | None = None
        self._sessions: dict[str, V3Session] = {}

    # ------------------------------------------------------------------ public
    def start(
        self,
        *,
        scenario: dict,
        profile_id: str,
        overrides: Overrides | None = None,
        real_time: bool = True,
        model_id: str = DEFAULT_RUN_MODEL,
        profile=None,
    ) -> dict:
        with self._lock:
            if self._active and self._active.status in ("running", "paused"):
                raise conflict(
                    "A V3 simulation session is already active. Stop it before starting another.",
                    {"active_session_id": self._active.session_id},
                )
            try:
                runtime = runtime_from_ids(
                    scenario=scenario,
                    profile_id=profile_id,
                    model_id=model_id,
                    overrides=overrides,
                    profile=profile,
                )
            except (ValueError, FileNotFoundError) as exc:
                raise bad_request(str(exc))
            session_id = new_id("v3sim")
            run_id = new_id("v3run")
            runtime.set_ids(run_id, session_id)
            session = V3Session(
                session_id=session_id,
                run_id=run_id,
                scenario_id=scenario["scenario_id"],
                scenario_name=scenario["scenario_name"],
                map_id=scenario["map_id"],
                profile_id=profile_id,
                model_id=model_id,
                seed=int(scenario["random_seed"]),
                real_time=real_time,
                runtime=runtime,
                overrides=overrides,
            )
            session.latest_simulation = self._session_message(session, "session")
            session.latest_sensors = self._empty_sensor_payload(session)
            session.latest_telemetry = self._empty_telemetry_payload(session)
            self._sessions[session_id] = session
            self._active = session
            self._prune()
            session.thread = _V3Worker(self, session)
            session.thread.start()
            logger.info(
                "v3_session_started",
                extra={"session_id": session_id, "run_id": run_id, "scenario": session.scenario_id},
            )
            return self.status(session_id)

    def pause(self, session_id: str) -> dict:
        session = self._require(session_id)
        if session.status != "running":
            raise conflict(f"Session is '{session.status}', not running.")
        session.paused.set()
        session.status = "paused"
        self._publish_session_state(session)
        return self.status(session_id)

    def resume(self, session_id: str) -> dict:
        session = self._require(session_id)
        if session.status != "paused":
            raise conflict(f"Session is '{session.status}', not paused.")
        session.status = "running"
        session.paused.clear()
        self._publish_session_state(session)
        return self.status(session_id)

    def stop(self, session_id: str) -> dict:
        session = self._require(session_id)
        session.stop_event.set()
        session.paused.clear()
        if session.thread and session.thread.is_alive():
            session.thread.join(timeout=10.0)
        if not session.finalized:
            self._finalize(session)
        return self.status(session_id)

    def reset(self, session_id: str) -> dict:
        session = self._require(session_id)
        scenario = session.runtime.scenario
        profile = session.runtime.profile
        real_time = session.real_time
        overrides = session.overrides
        model_id = session.model_id
        self.stop(session_id)
        return self.start(
            scenario=scenario,
            profile_id=profile.id,
            overrides=overrides,
            real_time=real_time,
            model_id=model_id,
            profile=profile,
        )

    def get(self, session_id: str) -> V3Session:
        return self._require(session_id)

    def status(self, session_id: str) -> dict:
        session = self._require(session_id)
        with session.lock:
            latest = session.latest_simulation
            payload = {
                "session_id": session.session_id,
                "run_id": session.run_id,
                "scenario_id": session.scenario_id,
                "scenario_name": session.scenario_name,
                "map_id": session.map_id,
                "profile_id": session.profile_id,
                "model_id": session.model_id,
                "seed": session.seed,
                "real_time": session.real_time,
                "status": session.status,
                "source": "local_simulation",
                "sensor_mode": "lidar_only",
                "started_at": session.started_at,
                "finished_at": session.finished_at,
                "sim_time": round(session.runtime.sim.sim_time, 2),
                "tick": session.runtime.sim.tick,
                "frame_id": session.frame_id,
                "frames_processed": session.frames_processed,
                "done_reason": session.done_reason or session.runtime.done_reason,
                "error": session.error,
                "sensor_health": latest.get("sensor_health"),
                "safety": {
                    "emergency_active": session.safety.emergency_active,
                    "latched_reason": session.safety.latched_reason,
                    "event_count": session.event_count,
                },
                "perception": {
                    "clusters": len(latest.get("clusters", [])),
                    "tracks": len(latest.get("tracks", [])),
                    "fusion_counts": latest.get("fusion", {}).get("status_counts"),
                },
                "evidence": self._evidence_status(session),
            }
            if session.summary:
                metrics = session.summary.get("metrics", {})
                payload["summary"] = {
                    "outcome": session.summary.get("outcome"),
                    "success": session.summary.get("success"),
                    "metrics": metrics,
                    "v3_metrics": session.summary.get("v3_metrics"),
                }
            return payload

    def latest(self, session_id: str, channel: str) -> dict:
        session = self._require(session_id)
        with session.lock:
            if channel == "sensors":
                return copy.deepcopy(session.latest_sensors)
            if channel == "telemetry":
                return copy.deepcopy(session.latest_telemetry)
            return copy.deepcopy(session.latest_simulation)

    def list_sessions(self) -> list[dict]:
        with self._lock:
            sessions = list(self._sessions.values())
        return [self.status(session.session_id) for session in sessions]

    def shutdown(self) -> None:
        with self._lock:
            session = self._active
        if session and session.status in ("running", "paused"):
            self.stop(session.session_id)

    def verify_evidence(self, run_id: str) -> dict:
        run_dir = self.settings.reports_dir / "v3" / run_id
        if not run_dir.is_dir():
            raise not_found("v3 evidence package", run_id)
        return verify_v3_evidence(run_dir)

    # ----------------------------------------------------------------- internal
    def _require(self, session_id: str | None) -> V3Session:
        with self._lock:
            session = self._sessions.get(session_id or "")
        if session is None:
            raise not_found("v3 simulation session", str(session_id))
        return session

    def _prune(self) -> None:
        if len(self._sessions) <= MAX_SESSIONS:
            return
        finished = [
            sid for sid, session in self._sessions.items() if session.status in TERMINAL
        ]
        for session_id in finished[: len(self._sessions) - MAX_SESSIONS]:
            self._sessions.pop(session_id, None)

    def _on_frame(self, session: V3Session, frame: dict) -> None:
        with session.lock:
            session.frame_id += 1
            frame_id = session.frame_id
            sim_time = float(frame["sim_time"])
            dt = session.runtime.sim.dt
            result = session.pipeline.process(frame, frame_id=frame_id, dt=dt)
            evaluation = result["evaluation"]
            session.frames_processed += 1
            session.clusters_total += len(result["clusters"])
            session.points_total += len(result["points"])
            session.fused_total += result["fusion"]["status_counts"]["fused"]
            session.precision_sum += float(evaluation["precision"])
            session.recall_sum += float(evaluation["recall"])
            if evaluation["mean_error_m"] is not None:
                session.error_sum += float(evaluation["mean_error_m"])
                session.error_samples += 1

            health = {"lidar": {"healthy": result["sensor_health"]["lidar"]["healthy"]}}
            safety = session.safety.evaluate(
                sensor_health=health,
                sync_state=result["sync"]["state"],
                telemetry_gap_s=session.runtime.telemetry_gap_s,
                sim_connected=True,
                collisions=len(frame["collision"]),
                lane_violation=float(frame["lane_check"].get("overshoot", 0.0)) > 0.1,
            )
            if safety["new_emergency"]:
                session.emergency.trigger(
                    safety["latched_reason"] or "unknown", sim_time, "safety_monitor_v3"
                )
                observed = (
                    "simulation_emergency_brake"
                    if frame["control"].get("emergency")
                    else "stop_requested"
                )
                session.emergency.stop_applied(sim_time, observed_response=observed)
            for event in safety["events"]:
                session.event_count += 1
                if len(session.events) < MAX_EVENTS:
                    session.events.append({**event, "t": round(sim_time, 3)})
                else:
                    session.events_truncated = True

            simulation_payload = self._simulation_payload(session, frame, result, safety)
            sensor_payload = self._sensor_payload(session, result)
            telemetry_payload = self._telemetry_payload(session, frame, result, safety)
            session.latest_simulation = simulation_payload
            session.latest_sensors = sensor_payload
            session.latest_telemetry = telemetry_payload
            session.latest_safety = safety
            session.latest_fusion = result["fusion"]
            if session.status == "running" and session.runtime.done:
                session.status = "finalizing"

        self._publish("simulation", session, simulation_payload)
        self._publish("sensors", session, sensor_payload)
        self._publish("telemetry", session, telemetry_payload)

    def _simulation_payload(
        self, session: V3Session, frame: dict, result: dict, safety: dict
    ) -> dict:
        return {
            "type": "v3_simulation",
            "session_id": session.session_id,
            "run_id": session.run_id,
            "scenario_id": session.scenario_id,
            "scenario_name": session.scenario_name,
            "map_id": session.map_id,
            "seed": session.seed,
            "frame_id": session.frame_id,
            "sim_time": round(float(frame["sim_time"]), 2),
            "tick": frame["tick"],
            "source": "local_simulation",
            "sensor_mode": "lidar_only",
            "ego": frame["ego"],
            "actors": frame["actors"],
            "ground_truth": {
                "available": True,
                "usage": "3D scene view and evaluation only; never fed into a detector.",
            },
            "lidar": {
                "sensor_id": result["observation"]["sensor_id"],
                "sensor_type": result["observation"]["sensor_type"],
                "source": result["observation"]["source"],
                "point_count": len(result["points"]),
                "stream_point_count": len(result["stream_points"]),
                "points": [list(point) for point in result["stream_points"]],
            },
            "camera": result["camera"],
            "sensor_health": result["sensor_health"],
            "sync": result["sync"],
            "clusters": result["clusters"],
            "tracks": result["tracks"],
            "fusion": result["fusion"],
            "evaluation": result["evaluation"],
            "planning": frame.get("planning", {}),
            "prediction": {
                "method": frame["prediction"]["method"],
                "max_risk": frame["prediction"]["max_risk"],
                "unsafe": frame["prediction"]["unsafe"],
                "conflicts": frame["prediction"]["conflicts"][:5],
            },
            "control": frame["control"],
            "safety": safety,
            "models": session.pipeline.describe(),
            "safety_boundary": SAFETY_BOUNDARY,
        }

    def _sensor_payload(self, session: V3Session, result: dict) -> dict:
        return {
            "type": "v3_sensors",
            "session_id": session.session_id,
            "frame_id": session.frame_id,
            "source": "local_simulation",
            "sensor_mode": "lidar_only",
            "lidar": {
                "point_count": len(result["points"]),
                "stream_point_count": len(result["stream_points"]),
                "points": [list(point) for point in result["stream_points"]],
            },
            "camera": result["camera"],
            "sync": result["sync"],
            "sensor_health": result["sensor_health"],
            "clusters": result["clusters"],
            "models": session.pipeline.describe(),
            "safety_boundary": SAFETY_BOUNDARY,
        }

    def _telemetry_payload(
        self, session: V3Session, frame: dict, result: dict, safety: dict
    ) -> dict:
        return {
            "type": "v3_telemetry",
            "session_id": session.session_id,
            "frame_id": session.frame_id,
            "sim_time": round(float(frame["sim_time"]), 2),
            "tick": frame["tick"],
            "ego": frame["ego"],
            "actors": frame["actors"],
            "planning": frame.get("planning", {}),
            "prediction": frame["prediction"],
            "control": frame["control"],
            "tracks": result["tracks"],
            "fusion_counts": result["fusion"]["status_counts"],
            "evaluation": result["evaluation"],
            "safety": safety,
            "ai_latency_ms": frame.get("ai_latency_ms"),
            "safety_boundary": SAFETY_BOUNDARY,
        }

    def _empty_sensor_payload(self, session: V3Session) -> dict:
        return {
            "type": "v3_sensors",
            "session_id": session.session_id,
            "frame_id": 0,
            "source": "local_simulation",
            "sensor_mode": "lidar_only",
            "lidar": {"point_count": 0, "stream_point_count": 0, "points": []},
            "camera": session.pipeline.describe()["camera"],
            "sync": {"state": "pending", "pair": None},
            "sensor_health": session.pipeline.sensor_health(),
            "clusters": [],
            "models": session.pipeline.describe(),
            "safety_boundary": SAFETY_BOUNDARY,
        }

    def _empty_telemetry_payload(self, session: V3Session) -> dict:
        return {
            "type": "v3_telemetry",
            "session_id": session.session_id,
            "frame_id": 0,
            "sim_time": 0.0,
            "tick": 0,
            "ego": {},
            "actors": [],
            "tracks": [],
            "fusion_counts": {"fused": 0, "camera_only": 0, "lidar_only": 0},
            "safety": {"emergency_active": False, "events": []},
            "safety_boundary": SAFETY_BOUNDARY,
        }

    def _session_message(self, session: V3Session, kind: str) -> dict:
        return {
            "type": kind,
            "session_id": session.session_id,
            "run_id": session.run_id,
            "status": session.status,
            "scenario_id": session.scenario_id,
            "source": "local_simulation",
            "sensor_mode": "lidar_only",
            "safety_boundary": SAFETY_BOUNDARY,
        }

    def _evidence_status(self, session: V3Session) -> dict | None:
        if session.evidence is None:
            return None
        return {
            "path": session.evidence.get("path"),
            "files": session.evidence.get("files"),
            "manifest_sha256": session.evidence.get("manifest", {}).get("manifest_sha256"),
            "verified": session.evidence.get("verified"),
            "error": session.evidence_error,
        }

    def _finalize(self, session: V3Session) -> None:
        with session.lock:
            if session.finalized:
                return
            session.finalized = True
            summary = None
            summary_error = None
            try:
                summary = session.runtime.finalize()
            except Exception as exc:  # noqa: BLE001 - keep the session reportable
                summary_error = str(exc)
            status = self._resolve_status(session)
            session.status = status
            session.done_reason = (
                session.runtime.done_reason if session.runtime.done else None
            )
            session.summary = summary
            if summary_error:
                session.error = session.error or summary_error
            v3_metrics = self._v3_metrics(session)
            metrics = dict((summary or {}).get("metrics", {}))
            metrics.update(v3_metrics)
            session.finished_at = now_iso()
            evidence_error = None
            evidence = None
            try:
                evidence = write_v3_evidence(
                    self.settings.reports_dir,
                    session.run_id,
                    run_meta=self._run_meta(session, summary),
                    metrics=metrics,
                    events=self._evidence_events(session),
                    sensor_summary=self._sensor_summary(session),
                )
                verified = verify_v3_evidence(evidence["path"])
                evidence["verified"] = bool(verified["valid"])
                evidence["verification"] = verified
            except Exception as exc:  # noqa: BLE001 - evidence failure is reported
                logger.exception(
                    "v3_evidence_write_failed", extra={"session_id": session.session_id}
                )
                evidence_error = str(exc)
            session.evidence = evidence
            session.evidence_error = evidence_error
            if summary is not None:
                summary["v3_metrics"] = v3_metrics
            logger.info(
                "v3_session_finalized",
                extra={"session_id": session.session_id, "status": status},
            )
        self._publish_session_state(session)

    def _resolve_status(self, session: V3Session) -> str:
        if session.error:
            return "failed"
        if session.status == "stopped" or session.stop_event.is_set():
            return "stopped"
        if session.runtime.done:
            return "completed"
        return "stopped"

    def _v3_metrics(self, session: V3Session) -> dict:
        frames = max(1, session.frames_processed)
        return {
            "v3_frames_processed": session.frames_processed,
            "v3_points_total": session.points_total,
            "v3_points_mean": round(session.points_total / frames, 2),
            "v3_clusters_total": session.clusters_total,
            "v3_clusters_mean": round(session.clusters_total / frames, 3),
            "v3_fused_objects_total": session.fused_total,
            "v3_evaluation_precision_mean": round(session.precision_sum / frames, 3),
            "v3_evaluation_recall_mean": round(session.recall_sum / frames, 3),
            "v3_evaluation_mean_error_m": (
                round(session.error_sum / session.error_samples, 3)
                if session.error_samples
                else None
            ),
            "v3_sync_errors": len(session.pipeline.sync.errors()),
            "v3_safety_event_count": session.event_count,
            "v3_safety_events_truncated": session.events_truncated,
        }

    def _run_meta(self, session: V3Session, summary: dict | None) -> dict:
        runtime = session.runtime
        return {
            "scenario_id": session.scenario_id,
            "scenario_name": session.scenario_name,
            "map_id": session.map_id,
            "profile_id": session.profile_id,
            "model_id": session.model_id,
            "seed": session.seed,
            "real_time": session.real_time,
            "started_at": session.started_at,
            "finished_at": session.finished_at,
            "status": session.status,
            "done_reason": session.done_reason,
            "source": "local_simulation",
            "sensor_mode": "lidar_only",
            "version": V3_VERSION,
            "perception_models": session.pipeline.describe(),
            "simulation_config": {
                "dt_s": runtime.sim.dt,
                "ticks": runtime.sim.tick,
                "sim_time_s": round(runtime.sim.sim_time, 3),
            },
            "outcome": (summary or {}).get("outcome"),
            "success": (summary or {}).get("success"),
            "safety_boundary": SAFETY_BOUNDARY,
        }

    def _evidence_events(self, session: V3Session) -> list[dict]:
        events = list(session.events)
        if session.events_truncated:
            events.append(
                {
                    "rule": "events_truncated",
                    "severity": "info",
                    "message": f"Event list capped at {MAX_EVENTS} entries.",
                    "source": "evidence",
                    "required_response": "none",
                    "observed_response": "capped",
                    "data": {"total": session.event_count},
                }
            )
        return events

    def _sensor_summary(self, session: V3Session) -> dict:
        return {
            "mode": "lidar_only",
            "source": "local_simulation",
            "frames": session.frames_processed,
            "points_total": session.points_total,
            "points_stream_max": MAX_STREAM_POINTS,
            "lidar_model": session.pipeline.lidar.describe(),
            "camera_model": session.pipeline.describe()["camera"],
            "sync": session.pipeline.sync.stats(),
            "sync_errors": session.pipeline.sync.errors()[-50:],
            "note": (
                "Synthetic LiDAR derived from local simulator actor geometry. "
                "This is not a CARLA sensor capture and no camera stream is available."
            ),
        }

    def _publish(self, channel: str, session: V3Session, payload: dict) -> None:
        if self.streams is not None:
            self.streams.publish_threadsafe(channel, session.session_id, payload)

    def _publish_session_state(self, session: V3Session) -> None:
        message = self._session_message(session, "session")
        for channel in ("simulation", "sensors", "telemetry"):
            self._publish(channel, session, message)