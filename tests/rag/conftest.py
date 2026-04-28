from __future__ import annotations

import asyncio
import math
import os
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

FIXTURES_DIR = Path(__file__).parent / "fixtures"
EMBEDDING_DIM = 1536

# ── Fake embedding helpers ────────────────────────────────────────────────────


def make_unit_vec(dim: int = EMBEDDING_DIM, hot_index: int = 0) -> list[float]:
    """Create a unit vector with a single 1.0 at hot_index."""
    vec = [0.0] * dim
    vec[hot_index] = 1.0
    return vec


def make_uniform_vec(dim: int = EMBEDDING_DIM) -> list[float]:
    """Create a uniform unit vector (each element = 1/√dim)."""
    val = 1.0 / math.sqrt(dim)
    return [val] * dim


# ── Postgres + pgvector container ─────────────────────────────────────────────


@pytest.fixture(scope="session")
def pg_container():
    """Start a pgvector-enabled Postgres container for the test session."""
    try:
        from testcontainers.postgres import PostgresContainer  # type: ignore[import-untyped]
    except ImportError:
        pytest.skip("testcontainers not installed")

    with PostgresContainer(
        image="pgvector/pgvector:pg16",
        username="postgres",
        password="postgres",
        dbname="test_metadata",
    ) as container:
        yield container


@pytest.fixture(scope="session")
def metadata_db_url(pg_container: object) -> str:
    """Return the asyncpg URL for the test container."""
    raw: str = pg_container.get_connection_url()  # type: ignore[attr-defined]
    # Convert psycopg2 URL → asyncpg
    asyncpg_url = raw.replace("postgresql+psycopg2://", "postgresql+asyncpg://")
    return asyncpg_url


@pytest.fixture(scope="session")
def apply_migrations(metadata_db_url: str) -> None:
    """Run Alembic upgrade head once per test session."""
    from alembic import command as alembic_command
    from alembic.config import Config as AlembicConfig

    # Ensure env.py reads our test DB URL
    prev = os.environ.get("ANALYTICS_AI_METADATA_DB_URL", "")
    os.environ["ANALYTICS_AI_METADATA_DB_URL"] = metadata_db_url

    backend_root = Path(__file__).parent.parent.parent
    cfg = AlembicConfig(str(backend_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_root / "migrations"))

    try:
        alembic_command.upgrade(cfg, "head")
    finally:
        if prev:
            os.environ["ANALYTICS_AI_METADATA_DB_URL"] = prev
        else:
            os.environ.pop("ANALYTICS_AI_METADATA_DB_URL", None)


@pytest.fixture(scope="session")
def async_engine(metadata_db_url: str, apply_migrations: None):  # type: ignore[type-arg]
    """Session-scoped SQLAlchemy async engine bound to the test container."""
    engine = create_async_engine(metadata_db_url, echo=False)
    yield engine
    # Disposal happens implicitly when the container stops


@pytest.fixture
async def session(async_engine) -> AsyncSession:  # type: ignore[type-arg]
    """
    Per-test async session using SAVEPOINT for rollback isolation.
    All changes made during a test are rolled back at the end.
    """
    async with async_engine.connect() as conn:
        await conn.begin()
        async with AsyncSession(
            bind=conn, join_transaction_mode="create_savepoint"
        ) as sess:
            yield sess
        await conn.rollback()
