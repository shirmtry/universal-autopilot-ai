"""CARLA 1.0 live-validation package (simulation-only).

Nothing in this package connects to a real vehicle, actuator, CAN/OBD-II bus or
ECU. It only configures and drives a CARLA simulation server over its Python
API, and every live capability is gated by an explicit hardware report.
"""

from simulation.carla.config import PROFILE_PRESETS, CarlaConfig
from simulation.carla.control import CarlaVehicleControlAdapter
from simulation.carla.evidence import EvidenceWriter, verify_v3_1_evidence
from simulation.carla.lifecycle import CarlaLiveUnavailable, CarlaServerManager, ServerState
from simulation.carla.safety_bridge import CarlaSafetyBridge
from simulation.carla.scenarios import SCENARIOS, scenario_specs
from simulation.carla.sensors import CarlaLidarSensor, CarlaRgbCamera
from simulation.carla.service import CarlaService
from simulation.carla.session import CarlaSessionManager
from simulation.carla.sync import SensorSynchronizationManager
from simulation.carla.vehicle import CarlaVehicleManager

__all__ = [
    "PROFILE_PRESETS",
    "SCENARIOS",
    "CarlaConfig",
    "CarlaSafetyBridge",
    "CarlaServerManager",
    "CarlaService",
    "CarlaSessionManager",
    "CarlaVehicleControlAdapter",
    "CarlaVehicleManager",
    "CarlaLiveUnavailable",
    "CarlaLidarSensor",
    "CarlaRgbCamera",
    "EvidenceWriter",
    "SensorSynchronizationManager",
    "ServerState",
    "scenario_specs",
    "verify_v3_1_evidence",
]
