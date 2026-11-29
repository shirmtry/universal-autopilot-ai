"""Live simulation sessions with strict session isolation and WebSocket telemetry."""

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
from backend.app.services.run_service import drain_runtime, persist_run_result
from backend.app.simulator.runtime import Overrides, runtime_from_ids
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database
from simulation.local_simulator.maps import load_map
from simulation.local_simulator.profiles import VehicleProfile

logger = logging.getLogger("app.live")

TERMINAL = ("completed", "stopped", "failed")


@dataclass
class LiveSession:
    session_id: str
    run_id: str
    scenario_id: str
    scenario_name: str
    map_id: str
    profile_id: str
    seed: int
    real_time: bool
    runtime: object
    model_id: str = DEFAULT_RUN_MODEL
    overrides: Overrides | None = None
    status: str = "running"
    started_at: str = field(default_factory=now_iso)
    paused: threading.Event = field(default_factory=threading.Event)
    stop_event: threading.Event = field(default_factory=threading.Event)
    thread: threading.Thread | None = None
    finalized: bool = False
    summary: dict | None = None
    evidence: dict | None = None
    error: str | None = None


class _SessionWorker(threading.Thread):
    def __init__(self, service: "SimulationService", session: LiveSession):
        super().__init__(name=f"sim-{session.session_id}", daemon=True)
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
            logger.exception("live_session_failed", extra={"session_id": session.session_id})
            session.error = str(exc)
            session.status = "failed"
        finally:
            self.service._finalize(session)


class SimulationService:
    def __init__(self, db: Database, settings: Settings, broadcaster=None):
        self.db = db
        self.settings = settings
        self.broadcaster = broadcaster
        self._lock = threading.RLock()
        self._active: LiveSession | None = None

    # ------------------------------------------------------------------ public
    def start(
        self,
        *,
        scenario: dict,
        profile_id: str,
        overrides: Overrides | None = None,
        real_time: bool = True,
        model_id: str = DEFAULT_RUN_MODEL,
        profile: VehicleProfile | None = None,
    ) -> dict:
        with self._lock:
            if self._active and self._active.status in ("running", "paused"):
                raise conflict(
                    "A simulation session is already active. Stop or reset it before starting another.",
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
            session_id = new_id("sim")
            run_id = new_id("run")
            runtime.set_ids(run_id, session_id)
            repo.create_run(
                self.db,
                {
                    "id": run_id,
                    "session_id": session_id,
                    "scenario_id": scenario["scenario_id"],
                    "profile_id": profile_id,
                    "model_id": model_id,
                    "perception_mode": runtime.perception_config.mode,
                    "seed": int(scenario["random_seed"]),
                    "status": "running",
                    "started_at": now_iso(),
                    "config": {"real_time": real_time, "dt_s": runtime.sim.dt},
                },
            )
            repo.create_session(
                self.db,
                {
                    "id": session_id,
                    "scenario_id": scenario["scenario_id"],
                    "profile_id": profile_id,
                    "model_id": model_id,
                    "mode": "live",
                    "status": "running",
                    "seed": int(scenario["random_seed"]),
                    "started_at": now_iso(),
                    "config": {
                        "real_time": real_time,
                        "perception_mode": runtime.perception_config.mode,
                    },
                },
            )
            session = LiveSession(
                session_id=session_id,
                run_id=run_id,
                scenario_id=scenario["scenario_id"],
                scenario_name=scenario["scenario_name"],
                map_id=scenario["map_id"],
                profile_id=profile_id,
                seed=int(scenario["random_seed"]),
                real_time=real_time,
                runtime=runtime,
                overrides=overrides,
                model_id=model_id,
            )
            session.thread = _SessionWorker(self, session)
            self._active = session
            session.thread.start()
            logger.info("live_session_started", extra={"session_id": session_id, "run_id": run_id})
            return self._status_payload(session, include_frame=False)

    def pause(self, session_id: str) -> dict:
        session = self._require(session_id)
        if session.status != "running":
            raise conflict(f"Session is '{session.status}', not running.")
        session.paused.set()
        session.status = "paused"
        repo.update_session(self.db, session_id, status="paused")
        return self._status_payload(session, include_frame=False)

    def resume(self, session_id: str) -> dict:
        session = self._require(session_id)
        if session.status != "paused":
            raise conflict(f"Session is '{session.status}', not paused.")
        session.status = "running"
        session.paused.clear()
        repo.update_session(self.db, session_id, status="running")
        return self._status_payload(session, include_frame=False)

    def stop(self, session_id: str) -> dict:
        session = self._require(session_id)
        session.stop_event.set()
        session.paused.clear()
        if session.thread and session.thread.is_alive():
            session.thread.join(timeout=10.0)
        else:
            self._finalize(session)
        return self._status_payload(session, include_frame=False)

    def reset(
        self,
        session_id: str,
        *,
        scenario: dict | None = None,
        profile: VehicleProfile | None = None,
    ) -> dict:
        session = self._require(session_id)
        real_time = session.real_time
        scenario = scenario or repo.get_scenario_spec(self.db, session.scenario_id)
        profile_id = session.profile_id
        model_id = session.model_id
        overrides = session.overrides
        self.stop(session_id)
        return self.start(
            scenario=scenario,
            profile_id=profile_id,
            overrides=overrides,
            real_time=real_time,
            model_id=model_id,
            profile=profile,
        )

    def status(self) -> dict:
        with self._lock:
            if not self._active:
                return {"status": "idle", "session_id": None, "frame": None}
            return self._status_payload(self._active, include_frame=True)

    def world(self, map_id: str | None = None) -> dict:
        with self._lock:
            if map_id:
                map_data = load_map(map_id)
            elif self._active:
                map_data = self._active.runtime.map_data
            else:
                map_data = load_map("straight_road")
            geometry = map_data.to_geometry()
        geometry["active_session_id"] = self._active.session_id if self._active else None
        return geometry

    def shutdown(self) -> None:
        with self._lock:
            session = self._active
        if session and session.status in ("running", "paused"):
            self.stop(session.session_id)

    # ----------------------------------------------------------------- internal
    def _require(self, session_id: str | None) -> LiveSession:
        with self._lock:
            if not self._active or session_id != self._active.session_id:
                raise not_found("simulation session", str(session_id))
            return self._active

    def _on_frame(self, session: LiveSession, frame: dict) -> None:
        drain_runtime(self.db, session.run_id, session.runtime)
        if self.broadcaster:
            self.broadcaster(frame)
        if frame["tick"] % 10 == 0:
            repo.update_session(self.db, session.session_id, sim_time=frame["sim_time"])

    def _finalize(self, session: LiveSession) -> None:
        with self._lock:
            if session.finalized:
                return
            session.finalized = True
        try:
            drain_runtime(self.db, session.run_id, session.runtime)
            status = (
                "failed"
                if session.error
                else (
                    "completed"
                    if session.runtime.done and session.status != "stopped"
                    else "stopped"
                )
            )
            if session.status == "failed":
                status = "failed"
            elif session.status == "stopped":
                status = "stopped"
            elif session.runtime.done:
                status = "completed"
            result = persist_run_result(
                self.db, self.settings, session.run_id, session.runtime, status=status
            )
            session.summary = result["summary"]
            session.evidence = result["evidence"]
            session.status = status
            repo.update_session(
                self.db,
                session.session_id,
                status=status,
                sim_time=session.runtime.sim.sim_time,
                ended_at=now_iso(),
            )
            logger.info(
                "live_session_finalized", extra={"session_id": session.session_id, "status": status}
            )
        except Exception as exc:  # noqa: BLE001
            logger.exception(
                "live_session_finalize_failed", extra={"session_id": session.session_id}
            )
            session.error = str(exc)
            session.status = "failed"

    def _status_payload(self, session: LiveSession, include_frame: bool) -> dict:
        frame = session.runtime.latest_frame
        payload = {
            "status": session.status,
            "session_id": session.session_id,
            "run_id": session.run_id,
            "scenario_id": session.scenario_id,
            "scenario_name": session.scenario_name,
            "map_id": session.map_id,
            "profile_id": session.profile_id,
            "seed": session.seed,
            "real_time": session.real_time,
            "started_at": session.started_at,
            "sim_time": round(session.runtime.sim.sim_time, 2),
            "tick": session.runtime.sim.tick,
            "done_reason": session.runtime.done_reason,
            "error": session.error,
            "frame": None,
        }
        if include_frame and frame:
            payload["frame"] = copy.deepcopy(frame)
        if session.summary:
            payload["summary"] = {
                "outcome": session.summary.get("outcome"),
                "success": session.summary.get("success"),
                "done_reason": session.summary.get("done_reason"),
                "metrics": session.summary.get("metrics"),
                "evidence": session.summary.get("evidence"),
            }
        return payload
