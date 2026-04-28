from __future__ import annotations

from collections.abc import AsyncGenerator

import structlog
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.config import Settings

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)


def create_warehouse_db_engine(settings: Settings) -> AsyncEngine:
    """Create the async SQLAlchemy engine for the WAREHOUSE DB.

    This engine is ONLY for the warehouse Postgres instance.
    It must NEVER be used for the metadata DB.

    Defense-in-depth read-only enforcement:
    - Layer 1 (role): the DB role has only SELECT grants
    - Layer 2 (session): default_transaction_read_only = on via server_settings
    - Layer 3 (validator): sqlglot rejects non-SELECT before execution
    """
    import urllib.parse

    engine = create_async_engine(
        settings.warehouse_db_url,
        pool_size=settings.warehouse_db_pool_size,
        max_overflow=settings.warehouse_db_max_overflow,
        pool_pre_ping=True,
        pool_recycle=settings.warehouse_db_pool_recycle_seconds,
        echo=False,
        connect_args={
            "server_settings": {
                "default_transaction_read_only": "on",
                "idle_in_transaction_session_timeout": "10000",
                "search_path": "public",
                "application_name": "analytics-ai-warehouse",
            }
        },
    )

    host = urllib.parse.urlparse(settings.warehouse_db_url).hostname or "unknown"
    logger.info(
        "warehouse_db_engine_created",
        host=host,
        pool_size=settings.warehouse_db_pool_size,
    )
    return engine


def make_warehouse_db_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_warehouse_db_session(
    engine: AsyncEngine,
) -> AsyncGenerator[AsyncSession, None]:
    """Async context manager for scripts and background tasks."""
    factory = make_warehouse_db_session_factory(engine)
    async with factory() as session:
        yield session


# ── FastAPI dependency ────────────────────────────────────────────────────────

from fastapi import Request  # noqa: E402


async def get_warehouse_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: yields a session from the warehouse DB engine on app.state."""
    engine: AsyncEngine = request.app.state.warehouse_db_engine
    factory = make_warehouse_db_session_factory(engine)
    async with factory() as session:
        yield session
