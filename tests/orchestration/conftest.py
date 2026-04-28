"""Orchestration test fixtures — real warehouse DB, mocked metadata layer."""
from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from typing import AsyncIterator
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.auth.models import UserContext
from app.config import Settings

WAREHOUSE_SCHEMA = """
CREATE TABLE IF NOT EXISTS public.orders (
    id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id    UUID NOT NULL,
    status       TEXT NOT NULL DEFAULT 'pending',
    total_amount NUMERIC(10,2) NOT NULL DEFAULT 0,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
"""

TENANT_A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"
TENANT_B = "bbbbbbbb-bbbb-bbbb-bbbb-bbbbbbbbbbbb"

SEED_DATA = f"""
INSERT INTO public.orders (id, tenant_id, status, total_amount) VALUES
  ('11111111-1111-1111-1111-111111111111', '{TENANT_A}', 'completed', 100.00),
  ('22222222-2222-2222-2222-222222222222', '{TENANT_A}', 'pending',   50.00),
  ('33333333-3333-3333-3333-333333333333', '{TENANT_B}', 'completed', 200.00),
  ('44444444-4444-4444-4444-444444444444', '{TENANT_A}', 'completed', 75.00)
ON CONFLICT DO NOTHING;
"""


@pytest.fixture(scope="session")
def orch_warehouse_container():
    try:
        from testcontainers.postgres import PostgresContainer
    except ImportError:
        pytest.skip("testcontainers not installed")

    with PostgresContainer(
        image="postgres:16",
        username="postgres",
        password="postgres",
        dbname="test_orch_warehouse",
    ) as container:
        yield container


@pytest.fixture(scope="session")
def orch_warehouse_db_url(orch_warehouse_container) -> str:
    raw: str = orch_warehouse_container.get_connection_url()
    return raw.replace("postgresql+psycopg2://", "postgresql+asyncpg://")


@pytest.fixture(scope="session")
def orch_warehouse_engine(orch_warehouse_db_url: str):
    engine = create_async_engine(orch_warehouse_db_url, echo=False)
    yield engine


@pytest.fixture(scope="session", autouse=False)
def orch_seed_warehouse(orch_warehouse_engine):
    from sqlalchemy import text

    async def _setup():
        async with orch_warehouse_engine.begin() as conn:
            await conn.execute(text(WAREHOUSE_SCHEMA))
            await conn.execute(text(SEED_DATA))

    asyncio.get_event_loop().run_until_complete(_setup())


@pytest.fixture
async def orch_warehouse_session(orch_warehouse_engine, orch_seed_warehouse) -> AsyncIterator[AsyncSession]:
    async with orch_warehouse_engine.connect() as conn:
        await conn.begin()
        async with AsyncSession(bind=conn, join_transaction_mode="create_savepoint") as sess:
            yield sess
        await conn.rollback()


@pytest.fixture
def orch_warehouse_session_factory(orch_warehouse_engine, orch_seed_warehouse):
    """Session factory that wraps the seeded warehouse engine."""
    return async_sessionmaker(orch_warehouse_engine, expire_on_commit=False)


@pytest.fixture
def dummy_meta_session_factory():
    """A metadata session factory that yields a do-nothing mock session.

    All metadata functions (embed_text, retrieve_context, list_active_tables)
    are patched in tests, so the session itself is never really used.
    """
    mock_session = MagicMock()

    @asynccontextmanager
    async def _factory():
        yield mock_session

    return _factory


@pytest.fixture
def test_settings(orch_warehouse_db_url: str) -> Settings:
    return Settings(
        environment="local",
        warehouse_db_url=orch_warehouse_db_url,
        warehouse_statement_timeout_ms=5000,
        warehouse_row_cap=100,
        azure_openai_chat_deployment="gpt-4o",
        azure_openai_chat_temperature=0.0,
        azure_openai_chat_max_tokens=800,
        azure_openai_chat_timeout_seconds=30,
        llm_prompt_token_budget=12000,
        llm_retry_on_validation_error=True,
    )


@pytest.fixture
def mock_aoai_client() -> AsyncMock:
    return AsyncMock()


@pytest.fixture
def tenant_a_user() -> UserContext:
    return UserContext(
        user_id="user-aaa",
        tenant_id=TENANT_A,
        email="a@test.com",
        roles=[],
        token_expires_at=datetime.now(UTC) + timedelta(hours=1),
    )


@pytest.fixture
def tenant_b_user() -> UserContext:
    return UserContext(
        user_id="user-bbb",
        tenant_id=TENANT_B,
        email="b@test.com",
        roles=[],
        token_expires_at=datetime.now(UTC) + timedelta(hours=1),
    )
