# V2 Database Migration

This document describes how V1 databases are migrated in place, how to roll
back, and how the Alembic revision chain is verified.

## Revision chain

| Revision | Contents |
| --- | --- |
| `0001_v1_baseline` | Exact V1 schema (no benchmarks, no foreign keys) |
| `0002_v2_benchmarks` | `benchmarks` table and index; `schema_version = 2` |
| `0003_v2_integrity_fks` | Foreign keys on run/session/model children; `schema_version = 3` |

`HEAD_REVISION` is `0003_v2_integrity_fks` and lives in
[backend/app/storage/migrations.py](../backend/app/storage/migrations.py).
Migration scripts are under [backend/migrations/versions](../backend/migrations/versions).

## Automatic start-up upgrade

`ensure_schema()` runs before the application opens its connection:

1. Inspect for an `alembic_version` table.
2. If it is missing but application tables exist, infer the legacy revision:
   - `simulation_runs` present, no `benchmarks` → stamp `0001_v1_baseline`
   - `benchmarks` present, no run foreign keys → stamp `0002_v2_benchmarks`
   - run foreign keys present → stamp `0003_v2_integrity_fks`
3. Checkpoint the SQLite WAL and copy the database to
   `backend/data/backups/` when a schema change is pending.
4. Run `alembic upgrade head`.

This handles all three real states: fresh install, V1 database, and a V2
database created before Alembic was introduced. Alembic is the single source of
truth; the old `CREATE TABLE IF NOT EXISTS` script has been removed.

## Manual commands

Set the database URL first (defaults to the local SQLite file):

```bash
export UAA_DATABASE_URL=sqlite:///backend/data/autopilot.db   # optional

# Upgrade
backend/.venv/Scripts/python.exe -m alembic -c backend/migrations/alembic.ini upgrade head

# Show the current revision
backend/.venv/Scripts/python.exe -m alembic -c backend/migrations/alembic.ini current

# Downgrade one revision (destructive for the dropped structures)
backend/.venv/Scripts/python.exe -m alembic -c backend/migrations/alembic.ini downgrade 0002_v2_benchmarks
```

The same operations are available programmatically:

```python
from backend.app.core.config import Settings
from backend.app.storage.migrations import run_upgrade, run_downgrade

settings = Settings.from_env()
run_upgrade(settings)                       # backs up first
run_downgrade(settings, "0001_v1_baseline") # backs up first
```

## Rollback procedure

1. Stop the backend so no writes are in flight.
2. Copy the database (the automatic backup is in `backend/data/backups/`).
3. Run the downgrade command above to the desired revision.
4. Verify: `alembic current`, `PRAGMA foreign_key_list(simulation_events)` on
   SQLite, and the `schema_version` row in `schema_meta`.
5. Start the backend; start-up will upgrade again if the revision is behind
   head.

Downgrades intentionally remove data that has no representation in the older
schema (for example benchmark results when returning to `0001`). Keep the
pre-downgrade backup until the rollback is confirmed.

## PostgreSQL

The same Alembic scripts run on PostgreSQL. Batch mode is used only where
required; on PostgreSQL the foreign-key migration issues `ALTER TABLE`
statements directly. Set `UAA_DATABASE_URL` to a `postgresql://` URL and start
the backend, or run the Alembic CLI with the variable exported.

Because PostgreSQL cannot be backed up by copying a file, take a logical dump
before upgrading:

```bash
pg_dump "$UAA_DATABASE_URL" > backup-before-v2.sql
```

The automatic file backup only applies to SQLite.

## What the tests verify

`backend/tests/test_migrations.py` covers:

- fresh initialization to head and `schema_version = 3`;
- downgrade to V1 baseline and upgrade again;
- legacy V1 and legacy V2 databases (stamping, orphan cleanup, data
  preservation);
- a pre-migration backup file is written;
- foreign-key rejection and cascade deletion;
- four concurrent writers producing 100 durable rows;
- idempotent `ensure_schema()`.

`backend/tests/test_postgres_integration.py` runs the same repository contract
against PostgreSQL when `UAA_TEST_POSTGRES_URL` is set and skips otherwise. A
skipped test is reported as skipped, never as a pass.

```bash
backend/.venv/Scripts/python.exe -m pytest backend/tests/test_migrations.py -v
```

## Safety boundary

Migration tests and fixtures insert only synthetic simulator records for
virtual vehicles. No migration connects to CAN, OBD-II, ECUs, ROS 2 control
topics or any real vehicle system.