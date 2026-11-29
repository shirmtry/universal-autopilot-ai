"""Environment-understanding snapshots built from the current perception tracks."""

from __future__ import annotations

from simulation.local_simulator.maps import MapData, Route


class EnvironmentBuilder:
    def build(self, snapshot: dict, map_data: MapData, route: Route, perception: dict) -> dict:
        ego = snapshot["ego"]
        route_s = ego["route_s"]
        segment = route.segment_at(route_s)
        centerline = []
        s = route_s
        while s <= min(route.length, route_s + 80.0):
            point, _ = route.point_at(s)
            centerline.append([round(point[0], 2), round(point[1], 2)])
            s += 5.0
        lane = map_data.lanes.get(segment.lane_id)
        objects = []
        for track in perception["tracks"]:
            objects.append(
                {
                    "track_id": track["track_id"],
                    "kind": track["kind"],
                    "x": track["x"],
                    "y": track["y"],
                    "speed_kmh": track["speed_kmh"],
                    "distance_m": track["distance_m"],
                    "confidence": track["confidence"],
                }
            )
        signs = []
        for sign in map_data.signs:
            distance = (
                (sign["position"][0] - ego["x"]) ** 2 + (sign["position"][1] - ego["y"]) ** 2
            ) ** 0.5
            if distance <= 120:
                signs.append(
                    {
                        "id": sign["id"],
                        "type": sign["type"],
                        "value": sign.get("value"),
                        "position": sign["position"],
                        "distance_m": round(distance, 1),
                        "recognized": any(s["sign_id"] == sign["id"] for s in perception["signs"]),
                    }
                )
        return {
            "timestamp_s": snapshot["sim_time"],
            "map_id": map_data.id,
            "map_name": map_data.name,
            "road": {
                "current_lane": segment.lane_id,
                "lane_width_m": lane.width if lane else 3.5,
                "lane_speed_limit_kmh": round(segment.speed_limit_mps * 3.6, 1),
                "centerline_ahead": centerline,
                "route_length_m": round(route.length, 1),
                "route_s_m": round(route_s, 1),
                "intersections": list(map_data.intersections),
                "crosswalks": list(map_data.crosswalks),
            },
            "signals": snapshot.get("signals", []),
            "signs": signs,
            "objects": objects,
            "weather": snapshot.get("weather", {}),
            "traffic_density": "observed",
            "sensor_health": snapshot.get("sensor_health", {}),
            "object_count": len(objects),
            "source": "perception_tracks",
        }
