# Planning extension point

The active planner is `backend/app/planning/planner.py`: deterministic lane-graph following
with obstacle follow/stop, signal compliance, curvature and weather caps, route-end creep and
emergency safe stop.

Any replacement must keep the output contract (`target_speed`, target point, `reason`) and
must never bypass the independent safety monitor.
