"""Tests for app.rag.repository functions."""
from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.models import MetaTable
from app.rag.repository import (
    count_active_metadata,
    deactivate_missing_columns,
    deactivate_missing_examples,
    deactivate_missing_tables,
    update_column_embedding,
    update_example_embedding,
    upsert_column,
    upsert_example,
    upsert_table,
)
from app.rag.schemas import ColumnSchema, ExampleSchema, TableSchema

# ── Fixtures ──────────────────────────────────────────────────────────────────

TABLE_SCHEMA = TableSchema(
    schema_name="test",
    table_name="sales",
    business_name="Sales",
    description="Sales data.",
    tenant_scoped=True,
    columns=[
        ColumnSchema(
            column_name="id",
            data_type="uuid",
            description="Primary key.",
            is_filter_required=False,
        ),
        ColumnSchema(
            column_name="tenant_id",
            data_type="uuid",
            description="Tenant FK.",
            is_filter_required=True,
        ),
        ColumnSchema(
            column_name="amount",
            data_type="numeric",
            description="Sale amount.",
            synonyms=["revenue"],
            sample_values=["100.00"],
        ),
    ],
)

EXAMPLE_SCHEMA = ExampleSchema(
    nl_prompt="Total sales?",
    sql="SELECT SUM(amount) FROM test.sales WHERE tenant_id = :tid",
    tags=["sum", "sales"],
    difficulty="easy",
)


# ── Table upsert ──────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("apply_migrations")
class TestUpsertTable:
    async def test_insert(self, session: AsyncSession) -> None:
        table = await upsert_table(session, TABLE_SCHEMA)
        assert table.id is not None
        assert table.schema_name == "test"
        assert table.table_name == "sales"
        assert table.business_name == "Sales"
        assert table.is_active is True

    async def test_upsert_updates_description(self, session: AsyncSession) -> None:
        schema_v1 = TABLE_SCHEMA
        schema_v2 = TableSchema(
            **{**TABLE_SCHEMA.model_dump(), "description": "Updated description."}
        )
        t1 = await upsert_table(session, schema_v1)
        t2 = await upsert_table(session, schema_v2)
        assert t1.id == t2.id
        assert t2.description == "Updated description."


# ── Column upsert ─────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("apply_migrations")
class TestUpsertColumn:
    async def test_insert_column(self, session: AsyncSession) -> None:
        table = await upsert_table(session, TABLE_SCHEMA)
        col_schema = ColumnSchema(
            column_name="revenue",
            data_type="numeric",
            description="Revenue column.",
            synonyms=["sales"],
            sample_values=["50.00"],
            is_filter_required=False,
        )
        col = await upsert_column(session, table.id, col_schema)
        assert col.id is not None
        assert col.column_name == "revenue"
        assert col.table_id == table.id

    async def test_upsert_updates_synonyms(self, session: AsyncSession) -> None:
        table = await upsert_table(session, TABLE_SCHEMA)
        col_schema = ColumnSchema(
            column_name="price",
            data_type="numeric",
            description="Price.",
            synonyms=["cost"],
        )
        c1 = await upsert_column(session, table.id, col_schema)
        col_schema2 = ColumnSchema(
            column_name="price",
            data_type="numeric",
            description="Price.",
            synonyms=["cost", "fee"],
        )
        c2 = await upsert_column(session, table.id, col_schema2)
        assert c1.id == c2.id
        assert "fee" in c2.synonyms


# ── Deactivation ──────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("apply_migrations")
class TestDeactivation:
    async def test_deactivate_missing_tables(self, session: AsyncSession) -> None:
        t1_schema = TABLE_SCHEMA
        t2_schema = TableSchema(
            schema_name="test",
            table_name="orders",
            business_name="Orders",
            description="Orders.",
            tenant_scoped=True,
            columns=[
                ColumnSchema(column_name="id", data_type="uuid", description="PK.")
            ],
        )
        t1 = await upsert_table(session, t1_schema)
        await upsert_table(session, t2_schema)

        # Keep only t1
        present = {("test", "sales")}
        deactivated = await deactivate_missing_tables(session, present)
        await session.flush()

        assert deactivated == 1
        await session.refresh(t1)
        assert t1.is_active is True

    async def test_deactivate_missing_columns(self, session: AsyncSession) -> None:
        table = await upsert_table(session, TABLE_SCHEMA)
        c1 = await upsert_column(
            session,
            table.id,
            ColumnSchema(column_name="a", data_type="text", description="A."),
        )
        await upsert_column(
            session,
            table.id,
            ColumnSchema(column_name="b", data_type="text", description="B."),
        )

        deactivated = await deactivate_missing_columns(session, table.id, {"a"})
        await session.flush()

        assert deactivated == 1
        await session.refresh(c1)
        assert c1.is_active is True  # "a" was in present set

    async def test_deactivate_missing_examples(self, session: AsyncSession) -> None:
        e1 = await upsert_example(session, EXAMPLE_SCHEMA)
        e2_schema = ExampleSchema(
            nl_prompt="Another example?",
            sql="SELECT 1",
        )
        await upsert_example(session, e2_schema)

        deactivated = await deactivate_missing_examples(session, {"Total sales?"})
        await session.flush()

        assert deactivated == 1
        await session.refresh(e1)
        assert e1.is_active is True


# ── Embedding updates ─────────────────────────────────────────────────────────


@pytest.mark.usefixtures("apply_migrations")
class TestEmbeddingUpdates:
    async def test_update_column_embedding(self, session: AsyncSession) -> None:
        table = await upsert_table(session, TABLE_SCHEMA)
        col = await upsert_column(
            session,
            table.id,
            ColumnSchema(column_name="emb_col", data_type="text", description="E."),
        )
        vec = [0.1] * 1536
        await update_column_embedding(session, col.id, vec, "abc123")
        await session.flush()
        await session.refresh(col)
        assert col.embedding_source_hash == "abc123"

    async def test_update_example_embedding(self, session: AsyncSession) -> None:
        ex = await upsert_example(session, EXAMPLE_SCHEMA)
        vec = [0.2] * 1536
        await update_example_embedding(session, ex.id, vec, "def456")
        await session.flush()
        await session.refresh(ex)
        assert ex.embedding_source_hash == "def456"


# ── Count active metadata ─────────────────────────────────────────────────────


@pytest.mark.usefixtures("apply_migrations")
class TestCountActiveMetadata:
    async def test_returns_counts(self, session: AsyncSession) -> None:
        table = await upsert_table(session, TABLE_SCHEMA)
        await upsert_column(
            session,
            table.id,
            ColumnSchema(column_name="c1", data_type="text", description="C1."),
        )
        await upsert_example(session, EXAMPLE_SCHEMA)
        await session.flush()

        counts = await count_active_metadata(session)
        assert counts["tables"] >= 1
        assert counts["columns"] >= 1
        assert counts["examples"] >= 1

    async def test_empty_db_returns_zeros(self, session: AsyncSession) -> None:
        counts = await count_active_metadata(session)
        assert counts["tables"] == 0
        assert counts["columns"] == 0
        assert counts["examples"] == 0
