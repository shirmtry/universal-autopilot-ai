# Database and Persistence

Universal Autopilot AI stores simulation metadata in a relational database. The
default is SQLite; PostgreSQL is supported through the same repository
interface. Schema changes are managed exclusively by Alembic.

> Simulation-only platform. Persisted records describe virtual vehicles,
> simulator runs and evidence packages. They are not real-world vehicle data and
> are not proof of on-road safety.

## Backends

| Backend | When | Driver | URL |
| --- | --- | --- | --- |
| SQLite (default) | Local development, CI, single-process deployments | stdlib `sqlite3`, WAL | `sqlite:///<path>` derived from `UAA_DB_PATH` |
| PostgreSQL | Shared or multi-process deployments | `psycopg` 3 | `UAA_DATABASE_URL=postgresql://user:pass@host:5432/db` |

The backend is selected by `Settings.resolved_database_url` and created by
`create_database()` in [backend/app/storage/database.py](../backend/app/storage/database.py).
`Database` (SQLite) and `PostgresDatabase` expose the same interface:
`execute`, `executemany`, `fetchall`, `fetchone`, `scalar`, `close`.

### Configuration

| Variable | Default | Purpose |
| --- | --- | --- |
| `UAA_DB_PATH` | `backend/data/autopilot.db` | SQLite file location |
| `UAA_DATABASE_URL` | unset | Overrides backend; accepts `postgresql://` or `postgresql+psycopg://` |
| `UAA_REPORTS_DIR` | `reports/` | Evidence packages (outside the database) |

SQLite pragmas: `journal_mode=WAL`, `synchronous=NORMAL`, `foreign_keys=ON`.

### PostgreSQL quick start

```bash
# Local disposable server
docker run --rm -p 5432:5432 -e POSTGRES_PASSWORD=postgres postgres:16

export UAA_DATABASE_URL=postgresql://postgres:postgres@localhost:5432/postgres
backend/.venv/Scripts/python.exe -m uvicorn backend.app.main:app --port 8000
```

Schema creation runs automatically on start-up through Alembic. To run the
opt-in integration test against a disposable database:

```bash
UAA_TEST_POSTGRES_URL=postgresql://postgres:postgres@localhost:5432/uaa_test \
  backend/.venv/Scripts/python.exe -m pytest backend/tests/test_postgres_integration.py -v
```

The test skips when the variable is unset; it is never silently reported as
passing.

## Schema overview

Migration `0001_v1_baseline` creates:

| Table | Contents |
| --- | --- |
| `schema_meta` | Human-readable schema version |
| `simulation_sessions` | Live simulator sessions |
| `simulation_runs` | Headless and live run records |
| `simulation_events` | Time-stamped runtime events |
| `safety_events` | Independent safety-monitor interventions |
| `performance_metrics` | Evaluation metrics with formula, unit, source |
| `sensor_records` | Sensor-health transitions |
| `test_reports` | Evidence package pointers |
| `ai_models` / `model_versions` | Model registry and versions |
| `vehicle_profiles` | Built-in and custom **virtual** profiles |
| `scenarios` | Scenario specifications |
| `settings` | Dashboard configuration |

`0002_v2_benchmarks` adds `benchmarks` (multi-seed run configurations and
statistics). `0003_v2_integrity_fks` adds:

- `simulation_runs.session_id → simulation_sessions.id` (`ON DELETE SET NULL`)
- `simulation_events.run_id`, `safety_events.run_id`,
  `performance_metrics.run_id`, `sensor_records.run_id`,
  `test_reports.run_id → simulation_runs.id` (`ON DELETE CASCADE`)
- `model_versions.model_id → ai_models.id` (`ON DELETE CASCADE`)

Reserved-word column names (`type`) are quoted by Alembic where required.

## Integrity and concurrency

- Foreign keys are enforced at the database level (SQLite: `PRAGMA
  foreign_keys=ON`; PostgreSQL: native constraints).
- SQLite writes are serialised by a process-wide `RLock`; WAL keeps readers
  non-blocking. The concurrency test runs four writers against one run and
  asserts all 100 rows are durable.
- Migrations clean orphan rows before adding constraints so populated V1
  databases upgrade safely.
- Evidence checksums and manifests live on disk; the database stores pointers
  and verification results, not the audit artifacts themselves.

## Backups

Before any pending schema change, `ensure_schema()` checkpoints the SQLite WAL
and copies the file to `backend/data/backups/` using a timestamped,
collision-safe name. The migration aborts if the database cannot be opened, so
no upgrade runs without a successful backup attempt. PostgreSQL deployments
should use their own snapshot tooling; see
[MIGRATION_V2.md](MIGRATION_V2.md).

## Migrations

All migration commands and rollback procedures are documented in
[MIGRATION_V2.md](MIGRATION_V2.md). The application never issues ad-hoc
`CREATE TABLE` statements; the schema is reproducible from Alembic alone.

## Limitations

- SQLite is designed for a single application process; horizontal scaling
  requires PostgreSQL.
- The PostgreSQL path is exercised by unit tests (URL/placeholder handling) and
  an opt-in integration test, not by CI unless a service container is
  configured.
- JSON payloads are stored as text; no server-side JSON indexing is provided.
- No ORM: SQL is explicit and reviewed by hand.