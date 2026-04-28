"""Tests for app.rag.retrieval (requires live pgvector DB via testcontainers)."""
from __future__ import annotations

import math

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.rag.models import MetaColumn, MetaExample, MetaTable
from app.rag.retrieval import retrieve_context, retrieve_relevant_columns, retrieve_relevant_examples
from app.rag.schemas import ColumnContext

EMBEDDING_DIM = 1536


# ── Helpers ───────────────────────────────────────────────────────────────────


def unit_vec(hot: int, dim: int = EMBEDDING_DIM) -> list[float]:
    """Unit vector with 1.0 at position `hot`."""
    v = [0.0] * dim
    v[hot] = 1.0
    return v


def uniform_vec(dim: int = EMBEDDING_DIM) -> list[float]:
    val = 1.0 / math.sqrt(dim)
    return [val] * dim


def make_settings(**overrides: object) -> Settings:
    base = {
        "environment": "local",
        "rag_column_top_k": 5,
        "rag_example_top_k": 3,
        "rag_distance_threshold": 0.7,
        "rag_include_sibling_columns": True,
        "metadata_db_url": "",
        "azure_openai_embedding_dimension": 1536,
    }
    return Settings(**{**base, **overrides})  # type: ignore[arg-type]


# ── Fixtures ──────────────────────────────────────────────────────────────────


@pytest.fixture
async def seeded_db(session: AsyncSession) -> dict[str, object]:
    """Insert two tables with columns and examples, set fake embeddings."""
    # Table 1: revenue-related
    t1 = MetaTable(
        schema_name="s",
        table_name="orders",
        business_name="Orders",
        description="Order data.",
        tenant_scoped=True,
    )
    session.add(t1)
    await session.flush()

    # Column with embedding close to "revenue" query (hot_index=0)
    c_amount = MetaColumn(
        table_id=t1.id,
        column_name="amount",
        data_type="numeric",
        description="Order amount.",
        synonyms=["revenue"],
        sample_values=["100"],
        is_sensitive=False,
        is_filter_required=False,
        embedding=unit_vec(0),
        embedding_source_hash="h1",
    )
    # Required-filter column (no embedding — must still be included when table matches)
    c_tenant = MetaColumn(
        table_id=t1.id,
        column_name="tenant_id",
        data_type="uuid",
        description="Tenant FK.",
        is_sensitive=False,
        is_filter_required=True,
    )
    session.add_all([c_amount, c_tenant])

    # Table 2: product-related
    t2 = MetaTable(
        schema_name="s",
        table_name="products",
        business_name="Products",
        description="Product catalogue.",
        tenant_scoped=True,
    )
    session.add(t2)
    await session.flush()

    # Column with orthogonal embedding (hot_index=1 — won't match "revenue" query)
    c_name = MetaColumn(
        table_id=t2.id,
        column_name="name",
        data_type="text",
        description="Product name.",
        embedding=unit_vec(1),
        embedding_source_hash="h3",
    )
    session.add(c_name)

    # Examples
    ex1 = MetaExample(
        nl_prompt="What is total revenue?",
        sql="SELECT SUM(amount) FROM s.orders WHERE tenant_id = :tid",
        tags=["revenue"],
        embedding=unit_vec(0),
        embedding_source_hash="ex1",
    )
    ex2 = MetaExample(
        nl_prompt="List all products.",
        sql="SELECT * FROM s.products WHERE tenant_id = :tid",
        tags=["products"],
        embedding=unit_vec(1),
        embedding_source_hash="ex2",
    )
    session.add_all([ex1, ex2])
    await session.flush()

    return {
        "t1_id": t1.id,
        "t2_id": t2.id,
        "c_amount_id": c_amount.id,
        "c_tenant_id": c_tenant.id,
        "ex1_id": ex1.id,
        "ex2_id": ex2.id,
    }


# ── retrieve_relevant_columns ─────────────────────────────────────────────────


@pytest.mark.usefixtures("apply_migrations")
class TestRetrieveRelevantColumns:
    async def test_matches_close_column(
        self, session: AsyncSession, seeded_db: dict[str, object]
    ) -> None:
        settings = make_settings()
        # Query embedding aligned with c_amount (index 0)
        tables = await retrieve_relevant_columns(session, unit_vec(0), settings)

        assert len(tables) == 1
        assert tables[0].table_name == "orders"

    async def test_includes_required_filter_column(
        self, session: AsyncSession, seeded_db: dict[str, object]
    ) -> None:
        settings = make_settings()
        tables = await retrieve_relevant_columns(session, unit_vec(0), settings)

        col_names = {c.column_name for c in tables[0].columns}
        assert "tenant_id" in col_names  # required-filter, no embedding

    async def test_includes_siblings_when_enabled(
        self, session: AsyncSession, seeded_db: dict[str, object]
    ) -> None:
        settings = make_settings(rag_include_sibling_columns=True)
        tables = await retrieve_relevant_columns(session, unit_vec(0), settings)

        # Both amount and tenant_id should be in columns for orders table
        col_names = {c.column_name for c in tables[0].columns}
        assert "amount" in col_names
        assert "tenant_id" in col_names

    async def test_no_match_above_threshold(
        self, session: AsyncSession, seeded_db: dict[str, object]
    ) -> None:
        # Use very tight threshold — uniform vec has distance ~1 to any unit vec
        settings = make_settings(rag_distance_threshold=0.01)
        tables = await retrieve_relevant_columns(session, uniform_vec(), settings)
        assert tables == []

    async def test_excludes_inactive_tables(
        self, session: AsyncSession, seeded_db: dict[str, object]
    ) -> None:
        from sqlalchemy import update
        from app.rag.models import MetaTable as MT

        await session.execute(
            update(MT).where(MT.id == seeded_db["t1_id"]).values(is_active=False)
        )
        await session.flush()

        settings = make_settings()
        tables = await retrieve_relevant_columns(session, unit_vec(0), settings)
        table_names = [t.table_name for t in tables]
        assert "orders" not in table_names

    async def test_returns_column_context_fields(
        self, session: AsyncSession, seeded_db: dict[str, object]
    ) -> None:
        settings = make_settings()
        tables = await retrieve_relevant_columns(session, unit_vec(0), settings)
        assert tables
        col: ColumnContext = tables[0].columns[0]
        assert col.schema_name == "s"
        assert col.table_name == "orders"
        assert col.distance >= 0.0


# ── retrieve_relevant_examples ────────────────────────────────────────────────


@pytest.mark.usefixtures("apply_migrations")
class TestRetrieveRelevantExamples:
    async def test_matches_close_example(
        self, session: AsyncSession, seeded_db: dict[str, object]
    ) -> None:
        settings = make_settings()
        examples = await retrieve_relevant_examples(session, unit_vec(0), settings)

        assert len(examples) == 1
        assert "revenue" in examples[0].nl_prompt.lower()

    async def test_top_k_limits_results(
        self, session: AsyncSession, seeded_db: dict[str, object]
    ) -> None:
        settings = make_settings(rag_example_top_k=1)
        # Query that could match multiple
        examples = await retrieve_relevant_examples(session, uniform_vec(), settings)
        assert len(examples) <= 1

    async def test_no_match_above_threshold(
        self, session: AsyncSession, seeded_db: dict[str, object]
    ) -> None:
        settings = make_settings(rag_distance_threshold=0.001)
        examples = await retrieve_relevant_examples(session, uniform_vec(), settings)
        assert examples == []


# ── retrieve_context ──────────────────────────────────────────────────────────


@pytest.mark.usefixtures("apply_migrations")
class TestRetrieveContext:
    async def test_returns_unified_context(
        self, session: AsyncSession, seeded_db: dict[str, object]
    ) -> None:
        settings = make_settings()
        ctx = await retrieve_context(session, "revenue", unit_vec(0), settings)

        assert ctx.query == "revenue"
        assert len(ctx.tables) >= 1
        assert len(ctx.examples) >= 1

    async def test_empty_db_returns_empty_context(
        self, session: AsyncSession
    ) -> None:
        settings = make_settings()
        ctx = await retrieve_context(session, "anything", unit_vec(0), settings)
        assert ctx.tables == []
        assert ctx.examples == []
