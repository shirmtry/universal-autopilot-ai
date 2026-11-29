"""Virtual ego-vehicle management for a CARLA simulation session.

Simulation-only: the vehicle is a CARLA actor. No actuator, CAN, OBD-II or ECU
interface exists in this module.
"""

from __future__ import annotations

from simulation.carla.connection import CarlaConnectionManager
from simulation.local_simulator.profiles import load_profile

# Map the project's virtual profile registry onto CARLA blueprint candidates.
PROFILE_BLUEPRINTS: dict[str, tuple[str, ...]] = {
    "veh_compact": ("vehicle.audi.a2", "vehicle.mini.cooper_s", "vehicle.tesla.model3"),
    "veh_sedan": ("vehicle.tesla.model3", "vehicle.audi.a2", "vehicle.bmw.grandtourer"),
    "veh_suv": ("vehicle.audi.etron", "vehicle.nissan.patrol", "vehicle.tesla.model3"),
    "veh_pickup": ("vehicle.nissan.patrol", "vehicle.tesla.cybertruck", "vehicle.tesla.model3"),
    "veh_sports": ("vehicle.ferrari.812", "vehicle.lincoln.mkz_2017", "vehicle.tesla.model3"),
    "veh_ev": ("vehicle.tesla.model3", "vehicle.audi.etron", "vehicle.nissan.leaf"),
    "veh_bus": ("vehicle.mitsubishi.fusorosa", "vehicle.tesla.model3"),
    "veh_truck": ("vehicle.carlamotors.firetruck", "vehicle.tesla.model3"),
    "veh_delivery": ("vehicle.carlamotors.european_hgv", "vehicle.tesla.model3"),
    "veh_research": ("vehicle.tesla.model3", "vehicle.lincoln.mkz_2017"),
}


class CarlaVehicleManager:
    def __init__(
        self,
        connection: CarlaConnectionManager,
        vehicle_profile_id: str = "veh_sedan",
        role_name: str = "hero",
    ):
        self.connection = connection
        self.profile = load_profile(vehicle_profile_id)
        self.role_name = role_name
        self.actor_id: int | None = None
        self.blueprint_id: str | None = None
        self.spawn_index: int | None = None

    # ------------------------------------------------------------- discovery
    def list_blueprints(self) -> list[dict]:
        return self.connection.require_connected().list_vehicle_blueprints()

    def resolve_blueprint(self, preferred: str | None = None) -> str:
        """Pick a blueprint that the running server actually advertises."""
        self.connection.require_connected()
        available = {str(bp["id"]) for bp in self.list_blueprints() if bp.get("is_vehicle")}
        candidates = [preferred] if preferred else []
        candidates.extend(PROFILE_BLUEPRINTS.get(self.profile.id, ()))
        candidates.extend(sorted(available)[:1])
        for candidate in candidates:
            if candidate and candidate in available:
                return candidate
        raise RuntimeError(
            f"No compatible CARLA vehicle blueprint for profile '{self.profile.id}'."
        )

    def spawn_points(self) -> list[dict]:
        return self.connection.require_connected().list_spawn_points()

    def spawn(self, spawn_index: int = 0, blueprint_id: str | None = None) -> dict:
        adapter = self.connection.require_connected()
        points = self.spawn_points()
        if not points:
            raise RuntimeError("CARLA map exposes no spawn points.")
        if not 0 <= int(spawn_index) < len(points):
            raise ValueError(f"spawn_index {spawn_index} is outside 0..{len(points) - 1}")
        resolved = self.resolve_blueprint(blueprint_id)
        library = adapter.world.get_blueprint_library()
        blueprint = library.find(resolved)
        if blueprint is None:
            raise RuntimeError(f"CARLA blueprint '{resolved}' disappeared from the library.")
        if hasattr(blueprint, "set_attribute"):
            try:
                blueprint.set_attribute("role_name", self.role_name)
            except Exception:  # noqa: BLE001 - attribute support varies per blueprint
                pass
        raw_points = adapter.world.get_map().get_spawn_points()
        transform = raw_points[int(spawn_index)]
        actor = adapter.world.spawn_actor(blueprint, transform)
        if actor is None:
            raise RuntimeError("CARLA refused to spawn the virtual ego vehicle.")
        self.actor_id = int(actor.id)
        self.blueprint_id = resolved
        self.spawn_index = int(spawn_index)
        adapter.state.actors.append(self.actor_id)
        location = getattr(transform, "location", None)
        adapter._actor_meta[self.actor_id] = {
            "blueprint_id": resolved,
            "spawn_index": int(spawn_index),
            "role_name": self.role_name,
            "vehicle_profile_id": self.profile.id,
            "x": round(float(getattr(location, "x", 0.0)), 2),
            "y": round(float(getattr(location, "y", 0.0)), 2),
        }
        return self.describe()

    # --------------------------------------------------------------- runtime
    def describe(self) -> dict:
        if self.actor_id is None:
            raise RuntimeError("No virtual ego vehicle has been spawned.")
        return {
            "actor_id": self.actor_id,
            "blueprint_id": self.blueprint_id,
            "spawn_index": self.spawn_index,
            "role_name": self.role_name,
            "vehicle_profile": {
                "id": self.profile.id,
                "name": self.profile.name,
                "category": self.profile.category,
                "length_m": self.profile.length,
                "width_m": self.profile.width,
                "height_m": self.profile.height,
                "mass_kg": self.profile.mass_kg,
                "max_speed_kmh": self.profile.max_speed_kmh,
            },
            "simulation_only": True,
            "real_vehicle_control": False,
        }

    def telemetry(self) -> dict:
        if self.actor_id is None:
            raise RuntimeError("No virtual ego vehicle has been spawned.")
        state = self.connection.require_connected().vehicle_state(self.actor_id)
        return {
            **state,
            "role_name": self.role_name,
            "vehicle_profile_id": self.profile.id,
            "simulation_only": True,
        }

    def sensor_mounts(self) -> dict:
        """Default mounting offsets derived from the profile's dimensions."""
        return {
            "camera": {
                "x": round(self.profile.length / 2 - 0.6, 2),
                "z": round(self.profile.height + 0.1, 2),
            },
            "lidar": {"x": 0.0, "z": round(self.profile.height + 0.5, 2)},
        }

    def destroy(self) -> bool:
        if self.actor_id is None:
            return False
        adapter = self.connection.adapter
        destroyed = False
        if adapter.world is not None:
            try:
                actor = adapter._find_actor(self.actor_id)
                actor.destroy()
                destroyed = True
            except Exception:  # noqa: BLE001 - actor may already be gone
                destroyed = False
        if self.actor_id in adapter.state.actors:
            adapter.state.actors.remove(self.actor_id)
        adapter._actor_meta.pop(self.actor_id, None)
        self.actor_id = None
        return destroyed
