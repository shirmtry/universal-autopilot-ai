"""Live CARLA tests. Skipped (BLOCKED) unless a real server is reachable.

These never fall back to fixtures. Run with a CARLA 1.0 server on
``CARLA_HOST:CARLA_RPC_PORT`` and ``UAA_CARLA_LIVE=1``.
"""

from __future__ import annotations

import pytest

from simulation.carla.config import CarlaConfig, live_enabled
from simulation.carla.lifecycle import _port_open
from simulation.carla.service import CarlaService


def _live_available() -> bool:
    config = CarlaConfig.from_env()
    return live_enabled() and _port_open(config.host, config.rpc_port)


pytestmark = [
    pytest.mark.carla_live,
    pytest.mark.skipif(
        not _live_available(),
        reason="BLOCKED: no live CARLA server (requires UAA_CARLA_LIVE=1 and open RPC port)",
    ),
]


@pytest.fixture()
def service():
    service = CarlaService()
    yield service
    try:
        service.disconnect()
    except Exception:  # noqa: BLE001 - teardown must not mask the test result
        pass


def test_live_handshake_reports_versions_and_maps(service):
    result = service.connect()
    status = result["status"]
    assert status["connected"] is True
    assert status["server_version"]
    assert result["versions"]["client_server_compatible"] is True
    maps = service.maps()
    assert maps["maps"]
    assert maps["current"]


def test_live_synchronized_camera_lidar_evidence(service):
    run = service.run_validation(
        {"frames": 5, "profile": "LOW", "scenario_id": "SCN_06_SYNCHRONIZED_FRAMES"}
    )
    assert run["frames_collected"] == 5
    assert run["metrics"]["synchronization"]["matched"] == 5
    assert run["metrics"]["camera_frames_saved"] >= 1
    assert run["metrics"]["lidar_sweeps_exported"] >= 1
    assert run["report"]["status"] == "PASS"
    assert run["evidence"]["verification"]["valid"] is True
    assert run["metrics"]["data_source"] == "carla_live"
