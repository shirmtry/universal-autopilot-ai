# Documentation

| Document | Contents |
| --- | --- |
| [ARCHITECTURE.md](ARCHITECTURE.md) | Layers, runtime tick order, storage, failure handling |
| [SIMULATION.md](SIMULATION.md) | Maps, kinematics, timestep contract, actors, determinism, live vs headless, limitations |
| [AI_PIPELINE.md](AI_PIPELINE.md) | Perception, tracking, prediction, planning, control and honest claims |
| [API.md](API.md) | REST endpoints, WebSocket frames, benchmarks, evidence verification, examples |
| [TESTING.md](TESTING.md) | Test strategy, modules, unit/E2E layout, CI and the manual release checklist |
| [BENCHMARKING.md](BENCHMARKING.md) | Multi-seed statistics, failure taxonomy, comparison, profiling |
| [DATABASE.md](DATABASE.md) | SQLite/PostgreSQL backends, schema, integrity, backups |
| [MIGRATION_V2.md](MIGRATION_V2.md) | Alembic revision chain, legacy stamping, rollback |
| [CARLA_INTEGRATION.md](CARLA_INTEGRATION.md) | Optional CARLA detection, install and honest limits |
| [SUMO_INTEGRATION.md](SUMO_INTEGRATION.md) | Optional SUMO detection, install and honest limits |
| [SAFETY.md](SAFETY.md) | Absolute prohibitions, safety rules and defence in depth |
| [V2_UPGRADE_AUDIT.md](V2_UPGRADE_AUDIT.md) | V1 audit findings (P0–P3) and V2 actions |
| [GITHUB.md](GITHUB.md) | Authentication, first publish and repository rules |

Start with the repository [README](../README.md) for quick-start commands.

All documentation describes a simulation-only platform. No page authorises real-vehicle
control, real-road deployment or real-world safety claims.