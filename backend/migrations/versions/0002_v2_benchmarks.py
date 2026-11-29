"""V2 benchmark storage.

Revision ID: 0002_v2_benchmarks
Revises: 0001_v1_baseline
Create Date: 2026-11-29
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_v2_benchmarks"
down_revision = "0001_v1_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "benchmarks",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("config_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("results_json", sa.Text(), nullable=False, server_default="{}"),
    )
    op.create_index("idx_benchmarks_created", "benchmarks", ["created_at"])
    op.execute("UPDATE schema_meta SET value = '2' WHERE key = 'schema_version'")


def downgrade() -> None:
    op.drop_index("idx_benchmarks_created", table_name="benchmarks")
    op.drop_table("benchmarks")
    op.execute("UPDATE schema_meta SET value = '1' WHERE key = 'schema_version'")
