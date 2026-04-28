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


def create_metadata_db_engine(settings: Settings) -> AsyncEngine:
    """Create the async SQLAlchemy engine for the METADATA DB.

    This engine is only for the metadata Postgres instance.
    It must never be used for the warehouse DB (added in Phase 3).
    """
    metadata_db_engine = create_async_engine(
        settings.metadata_db_url,
        pool_size=settings.metadata_db_pool_size,
        max_overflow=settings.metadata_db_max_overflow,
        pool_pre_ping=True,
        pool_recycle=settings.metadata_db_pool_recycle_seconds,
        echo=False,
    )
    import urllib.parse

    host = urllib.parse.urlparse(settings.metadata_db_url).hostname or "unknown"
    logger.info("metadata_db_engine_created", host=host, pool_size=settings.metadata_db_pool_size)
    return metadata_db_engine


def make_metadata_db_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)


async def get_metadata_db_session(engine: AsyncEngine) -> AsyncGenerator[AsyncSession, None]:
    """Async context manager for scripts and background tasks."""
    factory = make_metadata_db_session_factory(engine)
    async with factory() as session:
        yield session


# ── FastAPI dependency ────────────────────────────────────────────────────────

from fastapi import Request  # noqa: E402


async def get_metadata_db(request: Request) -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency: yields a session from the metadata DB engine on app.state."""
    engine: AsyncEngine = request.app.state.metadata_db_engine
    factory = make_metadata_db_session_factory(engine)
    async with factory() as session:
        yield session
