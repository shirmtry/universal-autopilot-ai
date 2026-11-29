"""Typed interfaces for the autonomous-driving pipeline.

These protocols describe the stable contracts between perception, prediction,
planning, control and safety. Concrete engines in V2 satisfy them structurally;
tests assert the wiring so a swap cannot silently break the closed loop.

Simulation-only: no interface here touches real actuators, CAN, OBD-II or ECUs.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

Snapshot = dict[str, Any]
Config = dict[str, Any]
Tracks = list[dict[str, Any]]
MapSigns = tuple[dict[str, Any], ...]


@runtime_checkable
class PerceptionInterface(Protocol):
    def reset(self) -> None: ...

    def process(
        self,
        snapshot: Snapshot,
        config: Any,
        map_signs: MapSigns,
        dt: float = 0.1,
    ) -> dict[str, Any]: ...


@runtime_checkable
class PredictionInterface(Protocol):
    def predict(
        self,
        tracks: Tracks,
        ego: dict[str, Any],
        route: Any,
        weather: dict[str, Any],
    ) -> dict[str, Any]: ...


@runtime_checkable
class PlanningInterface(Protocol):
    def plan(
        self,
        *,
        snapshot: Snapshot,
        route: Any,
        map_data: Any,
        tracks: Tracks,
        prediction: dict[str, Any],
        exposure: dict[str, Any],
        emergency: bool,
        sensor_degraded: bool,
    ) -> dict[str, Any]: ...


@runtime_checkable
class ControlInterface(Protocol):
    def reset(self) -> None: ...

    def compute(
        self,
        ego: dict[str, Any],
        plan: dict[str, Any],
        dt: float,
        emergency: bool = False,
    ) -> dict[str, Any]: ...


@runtime_checkable
class SafetyInterface(Protocol):
    def reset(self) -> None: ...

    def evaluate(
        self,
        *,
        snapshot: Snapshot,
        collisions: list[dict[str, Any]],
        lane_check: dict[str, Any],
        telemetry_gap_s: float,
    ) -> dict[str, Any]: ...
