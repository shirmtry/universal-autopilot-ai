# Perception extension point

The active perception implementation is `backend/app/perception/engine.py`. It supports:

- `ground_truth` — simulated actor poses inside sensor range, labelled as ground truth;
- `demo_perception` — deterministic synthetic noise/misses, labelled as a demonstration.

Neither mode is computer-vision accuracy. Put candidate model descriptors in this folder and
register them in `ai/model_registry/registry.json`.
