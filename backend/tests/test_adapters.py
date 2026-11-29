"""Honesty tests for the optional CARLA and SUMO adapters.

The adapters must never report availability without a successful detection, and
they must never expose a real-vehicle control path. Integration tests at the end
of this file run only when an operator explicitly opts in.
"""

from __future__ import annotations

import contextlib
import importlib.util
import os
import types

import pytest

from simulation.carla_adapter import adapter as carla_module
from simulation.sumo_adapter import adapter as sumo_module


def _no_package(_name: str):
    return None


def _fake_spec(_name: str):
    return object()


def _fake_socket(address, timeout=None):  # noqa: ARG001 - signature mirrors socket
    return contextlib.nullcontext()


def _refuse_socket(address, timeout=None):  # noqa: ARG001
    raise OSError("connection refused")


# --------------------------------------------------------------------- CARLA
def test_carla_missing_package_reports_unavailable(monkeypatch):
    monkeypatch.delenv("CARLA_HOST", raising=False)
    monkeypatch.delenv("CARLA_PORT", raising=False)
    monkeypatch.setattr(importlib.util, "find_spec", _no_package)

    status = carla_module.CarlaAdapter().detect(probe_server=False)

    assert status.available is False
    assert status.package_installed is False
    payload = status.to_dict()
    assert payload["real_vehicle_control"] is False
    assert "not installed" in payload["reason"]


def test_carla_package_without_server_is_not_available(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", _fake_spec)
    monkeypatch.setattr(carla_module.socket, "create_connection", _refuse_socket)

    status = carla_module.CarlaAdapter(host="127.0.0.1", port=2999).detect()

    assert status.package_installed is True
    assert status.server_reachable is False
    assert status.available is False
    assert "2999" in status.reason


def test_carla_detects_reachable_server(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", _fake_spec)
    monkeypatch.setattr(carla_module.socket, "create_connection", _fake_socket)

    status = carla_module.CarlaAdapter().detect()

    assert status.available is True
    assert status.server_reachable is True
    assert status.version is None  # version is only known after connect()


def test_carla_connect_raises_when_unavailable(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", _no_package)

    with pytest.raises(RuntimeError, match="CARLA unavailable"):
        carla_module.CarlaAdapter().connect()


def test_carla_connect_uses_client_when_available(monkeypatch):
    class FakeMap:
        name = "Town01"

    class FakeWorld:
        def get_map(self):
            return FakeMap()

    class FakeClient:
        def __init__(self, host, port):
            self.host = host
            self.port = port

        def set_timeout(self, timeout):
            self.timeout = timeout

        def get_world(self):
            return FakeWorld()

        def get_client_version(self):
            return "0.9.15"

    fake_carla = types.SimpleNamespace(Client=FakeClient)
    monkeypatch.setitem(__import__("sys").modules, "carla", fake_carla)
    monkeypatch.setattr(importlib.util, "find_spec", _fake_spec)
    monkeypatch.setattr(carla_module.socket, "create_connection", _fake_socket)

    adapter = carla_module.CarlaAdapter(host="10.0.0.5", port=2001)
    result = adapter.connect(timeout_s=1.5)

    assert result["map"] == "Town01"
    assert result["simulation_only"] is True
    assert result["status"]["version"] == "0.9.15"
    assert adapter.client is not None
    adapter.disconnect()
    assert adapter.client is None


# ---------------------------------------------------------------------- SUMO
def test_sumo_missing_package_reports_unavailable(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", _no_package)
    monkeypatch.delenv("SUMO_HOME", raising=False)
    monkeypatch.setattr(sumo_module.shutil, "which", lambda _name: None)

    status = sumo_module.SumoAdapter().detect()

    assert status.available is False
    assert status.package_installed is False
    assert status.binary_found is False
    payload = status.to_dict()
    assert payload["real_vehicle_control"] is False
    assert "traci" in payload["reason"]


def test_sumo_requires_binary_or_home(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", _fake_spec)
    monkeypatch.delenv("SUMO_HOME", raising=False)
    monkeypatch.setattr(sumo_module.shutil, "which", lambda _name: None)

    status = sumo_module.SumoAdapter().detect()

    assert status.package_installed is True
    assert status.available is False
    assert "SUMO_HOME" in status.reason


def test_sumo_available_with_home(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", _fake_spec)
    monkeypatch.setenv("SUMO_HOME", "/opt/sumo")
    monkeypatch.setattr(sumo_module.shutil, "which", lambda _name: None)

    status = sumo_module.SumoAdapter().detect()

    assert status.available is True
    assert status.sumo_home == "/opt/sumo"


def test_sumo_load_flow_requires_availability(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", _no_package)

    with pytest.raises(RuntimeError, match="SUMO unavailable"):
        sumo_module.SumoAdapter().load_flow("flows/example.rou.xml")


def test_sumo_load_flow_checks_existing_file(monkeypatch):
    monkeypatch.setattr(importlib.util, "find_spec", _fake_spec)
    monkeypatch.setenv("SUMO_HOME", "/opt/sumo")

    with pytest.raises(FileNotFoundError):
        sumo_module.SumoAdapter().load_flow("flows/missing.rou.xml")


# --------------------------------------------------- opt-in real integrations
@pytest.mark.skipif(
    os.environ.get("UAA_TEST_CARLA") != "1",
    reason="Set UAA_TEST_CARLA=1 with a running CARLA server to run this test.",
)
def test_carla_live_connection():
    adapter = carla_module.CarlaAdapter()
    result = adapter.connect()
    try:
        assert result["simulation_only"] is True
        assert result["map"]
    finally:
        adapter.disconnect()


@pytest.mark.skipif(
    os.environ.get("UAA_TEST_SUMO") != "1",
    reason="Set UAA_TEST_SUMO=1 with SUMO installed to run this test.",
)
def test_sumo_live_binary_detection():
    status = sumo_module.SumoAdapter().detect()
    assert status.available is True
