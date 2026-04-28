from __future__ import annotations

import asyncio
import os
from pathlib import Path

import pytest
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

WAREHOUSE_SCHEMA = """
CREATE TABLE IF NOT EXISTS public.orders (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL,
    status      TEXT NOT NULL DEFAULT 'pending',
    total_amount NUMERIC(10,2) NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS public.products (
    id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    tenant_id   UUID NOT NULL,
    name        TEXT NOT NULL,
    price       NUMERIC(10,2) NOT NULL DEFAULT 0,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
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

INSERT INTO public.products (id, tenant_id, name, price) VALUES
  ('aaaaaaaa-0001-0001-0001-000000000001', '{TENANT_A}', 'Widget',  9.99),
  ('aaaaaaaa-0002-0002-0002-000000000002', '{TENANT_B}', 'Gadget', 19.99)
ON CONFLICT DO NOTHING;
"""


@pytest.fixture(scope="session")
def warehouse_pg_container():
    try:
        from testcontainers.postgres import PostgresContainer
    except ImportError:
        pytest.skip("testcontainers not installed")

    with PostgresContainer(
        image="postgres:16",
        username="postgres",
        password="postgres",
        dbname="test_warehouse",
    ) as container:
        yield container


@pytest.fixture(scope="session")
def warehouse_db_url(warehouse_pg_container) -> str:
    raw: str = warehouse_pg_container.get_connection_url()
    return raw.replace("postgresql+psycopg2://", "postgresql+asyncpg://")


@pytest.fixture(scope="session")
def warehouse_engine(warehouse_db_url: str):
    engine = create_async_engine(warehouse_db_url, echo=False)
    yield engine


@pytest.fixture(scope="session", autouse=False)
def seed_warehouse(warehouse_engine):
    """Create schema and seed rows once per session."""
    async def _setup():
        from sqlalchemy import text
        async with warehouse_engine.begin() as conn:
            await conn.execute(text(WAREHOUSE_SCHEMA))
            await conn.execute(text(SEED_DATA))

    asyncio.get_event_loop().run_until_complete(_setup())


@pytest.fixture
async def warehouse_session(warehouse_engine, seed_warehouse) -> AsyncSession:
    async with warehouse_engine.connect() as conn:
        await conn.begin()
        async with AsyncSession(
            bind=conn, join_transaction_mode="create_savepoint"
        ) as sess:
            yield sess
        await conn.rollback()
