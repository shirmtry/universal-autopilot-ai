"""Alembic environment.

The database URL is resolved from the Alembic configuration when set, and
otherwise from ``Settings.resolved_database_url`` (``UAA_DATABASE_URL`` or the
local SQLite file). Batch mode is enabled so SQLite can perform table
rebuilds for foreign-key migrations.
"""

from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

target_metadata = None


def _database_url() -> str:
    explicit = config.attributes.get("database_url")
    if explicit:
        return explicit
    from_env = os.environ.get("UAA_DATABASE_URL", "").strip()
    if from_env:
        return from_env
    configured = config.get_main_option("sqlalchemy.url")
    if configured:
        return configured.replace("%%", "%")
    from backend.app.core.config import Settings

    return Settings.from_env().resolved_database_url


def run_migrations_offline() -> None:
    context.configure(
        url=_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section, {})
    section["sqlalchemy.url"] = _database_url()
    connectable = engine_from_config(section, prefix="sqlalchemy.", poolclass=pool.NullPool)
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=True,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
