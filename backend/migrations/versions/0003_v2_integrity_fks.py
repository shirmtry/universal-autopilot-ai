"""Referential integrity: foreign keys on run/session/model children.

Revision ID: 0003_v2_integrity_fks
Revises: 0002_v2_benchmarks
Create Date: 2026-11-29

Existing V1 databases may contain orphan rows because the original schema had
no constraints. Orphans are cleaned up before constraints are added so the
migration is safe on populated databases. SQLite rebuilds the affected tables
in batch mode; PostgreSQL issues ALTER TABLE statements directly.
"""

from __future__ import annotations

from alembic import op

revision = "0003_v2_integrity_fks"
down_revision = "0002_v2_benchmarks"
branch_labels = None
depends_on = None

CHILD_TABLES = (
    "simulation_events",
    "safety_events",
    "performance_metrics",
    "sensor_records",
    "test_reports",
)


def _recreate_mode() -> str:
    return "always" if op.get_bind().dialect.name == "sqlite" else "auto"


def _add_fk(table: str, name: str, ref: str, local: str, remote: str, ondelete: str) -> None:
    with op.batch_alter_table(table, recreate=_recreate_mode()) as batch:
        batch.create_foreign_key(name, ref, [local], [remote], ondelete=ondelete)


def _drop_fk(table: str, name: str) -> None:
    with op.batch_alter_table(table, recreate=_recreate_mode()) as batch:
        batch.drop_constraint(name, type_="foreignkey")


def upgrade() -> None:
    # Clean orphans left by the constraint-free V1 schema.
    op.execute(
        "UPDATE simulation_runs SET session_id = NULL WHERE session_id IS NOT NULL "
        "AND session_id NOT IN (SELECT id FROM simulation_sessions)"
    )
    for table in CHILD_TABLES:
        op.execute(f"DELETE FROM {table} WHERE run_id NOT IN (SELECT id FROM simulation_runs)")
    op.execute("DELETE FROM model_versions WHERE model_id NOT IN (SELECT id FROM ai_models)")

    _add_fk(
        "simulation_runs",
        "fk_runs_session",
        "simulation_sessions",
        "session_id",
        "id",
        "SET NULL",
    )
    for table in CHILD_TABLES:
        _add_fk(table, f"fk_{table}_run", "simulation_runs", "run_id", "id", "CASCADE")
    _add_fk("model_versions", "fk_model_versions_model", "ai_models", "model_id", "id", "CASCADE")

    op.execute("UPDATE schema_meta SET value = '3' WHERE key = 'schema_version'")


def downgrade() -> None:
    op.execute("UPDATE schema_meta SET value = '2' WHERE key = 'schema_version'")

    _drop_fk("model_versions", "fk_model_versions_model")
    for table in reversed(CHILD_TABLES):
        _drop_fk(table, f"fk_{table}_run")
    _drop_fk("simulation_runs", "fk_runs_session")
