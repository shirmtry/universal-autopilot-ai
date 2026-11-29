# Tracking extension point

The active tracker is `backend/app/perception/tracking.py`: greedy nearest-neighbour
association with a 3 m gate, confidence decay and track deletion after five misses.

Alternative trackers can be dropped here if they preserve the `Track.to_dict()` contract
used by prediction and the dashboard.
