from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from app.rag.models import Base

# Alembic Config object — gives access to alembic.ini values
config = context.config

# Set up Python logging from alembic.ini [loggers] section if present
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata

# ── URL resolution ─────────────────────────────────────────────────────────────
# Priority: env var > alembic.ini sqlalchemy.url
# Testcontainers injects a sync psycopg2 URL; production uses asyncpg.
# We normalise to asyncpg here for the async path and strip the +asyncpg
# prefix for the sync path so both modes work from the same env var.


def _get_url() -> str:
    raw = os.environ.get("ANALYTICS_AI_METADATA_DB_URL", "") or config.get_main_option(
        "sqlalchemy.url", ""
    )
    if not raw:
        raise RuntimeError(
            "No database URL found. "
            "Set ANALYTICS_AI_METADATA_DB_URL or sqlalchemy.url in alembic.ini."
        )
    return raw


def _async_url(raw: str) -> str:
    """Convert any postgresql:// or postgresql+psycopg2:// URL to asyncpg."""
    if raw.startswith("postgresql+asyncpg://"):
        return raw
    if raw.startswith("postgresql+psycopg2://"):
        return raw.replace("postgresql+psycopg2://", "postgresql+asyncpg://", 1)
    if raw.startswith("postgresql://"):
        return raw.replace("postgresql://", "postgresql+asyncpg://", 1)
    return raw


def _sync_url(raw: str) -> str:
    """Convert any postgresql URL to a plain psycopg2-compatible URL."""
    if "+asyncpg" in raw:
        return raw.replace("+asyncpg", "", 1)
    if "+psycopg2" in raw:
        return raw
    if raw.startswith("postgresql://"):
        return raw
    return raw


# ── Offline mode (generate SQL without connecting) ────────────────────────────


def run_migrations_offline() -> None:
    url = _sync_url(_get_url())
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


# ── Online async mode (production / normal CLI) ───────────────────────────────


def do_run_migrations(connection: Connection) -> None:
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    raw = _get_url()
    cfg = config.get_section(config.config_ini_section, {})
    cfg["sqlalchemy.url"] = _async_url(raw)

    connectable = async_engine_from_config(
        cfg,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


def run_migrations_online() -> None:
    # Testcontainers injects a sync psycopg2 URL and calls this from a
    # synchronous test setup — detect that and fall back to sync execution.
    raw = _get_url()
    if "+asyncpg" not in raw and "postgresql+psycopg2" in raw:
        # Sync path for testcontainers (psycopg2 URL injected directly)
        from sqlalchemy import create_engine

        engine = create_engine(raw, poolclass=pool.NullPool)
        with engine.connect() as connection:
            do_run_migrations(connection)
        engine.dispose()
    else:
        asyncio.run(run_async_migrations())


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
