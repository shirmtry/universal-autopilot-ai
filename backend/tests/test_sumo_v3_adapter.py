"""Fixture tests for the SUMO V3 traffic adapter (no live SUMO required)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

from simulation.sumo_adapter import adapter as sumo_module

FIXTURE = (
    Path(__file__).resolve().parents[2] / "simulation" / "sumo" / "fixtures" / "traffic_basic.json"
)


def test_load_traffic_fixture_parses_state():
    adapter = sumo_module.SumoAdapter()
    state = adapter.load_traffic_fixture(FIXTURE)
    assert state["source"] == "sumo_fixture"
    assert state["clock"] == {"step": 42, "time_s": 4.2}
    assert state["statistics"] == {"vehicles": 2, "traffic_lights": 1, "pedestrians": 1}
    assert state["vehicles"][0]["id"] == "veh_flow_1"
    assert state["traffic_lights"][0]["state"] == "green"
    assert state["simulation_only"] is True


def test_missing_fixture_raises(tmp_path):
    with pytest.raises(FileNotFoundError):
        sumo_module.SumoAdapter().load_traffic_fixture(tmp_path / "missing.json")


def test_traffic_state_normalises_types():
    state = sumo_module.SumoAdapter().traffic_state(
        {"step": "7", "time_s": "1.5", "vehicles": [{"id": 1}]}
    )
    assert state["clock"]["step"] == 7
    assert state["clock"]["time_s"] == 1.5
    assert state["vehicles"][0]["id"] == "1"
    assert state["vehicles"][0]["speed_mps"] == 0.0


def test_co_simulation_is_honestly_unsupported():
    status = sumo_module.SumoAdapter().co_simulation_status(
        carla_version="1.0.0", sumo_version="1.20.0"
    )
    assert status["supported"] is False
    assert "co-simulation" in status["reason"].lower()
    assert "independently" in status["reason"].lower()
    assert status["real_vehicle_control"] is False


def test_connect_raises_when_unavailable(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)
    with pytest.raises(RuntimeError, match="SUMO unavailable"):
        sumo_module.SumoAdapter().connect()


def test_status_marks_co_simulation_unsupported(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", lambda _name: None)
    status = sumo_module.SumoAdapter().status()
    assert status["co_simulation_supported"] is False
    assert status["traffic_fixtures"] is True
    assert status["simulation_only"] is True
