"""Tests for ORM model construction, repr, and relationships."""
from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.models import MetaColumn, MetaExample, MetaTable


@pytest.mark.usefixtures("apply_migrations")
class TestMetaTableModel:
    async def test_create_and_query(self, session: AsyncSession) -> None:
        table = MetaTable(
            schema_name="public",
            table_name="test_table",
            business_name="Test Table",
            description="A test table.",
            tenant_scoped=True,
        )
        session.add(table)
        await session.flush()

        assert table.id is not None
        assert table.is_active is True
        assert table.created_at is not None

    async def test_repr(self, session: AsyncSession) -> None:
        table = MetaTable(
            schema_name="s",
            table_name="t",
            business_name="B",
            description="D",
            tenant_scoped=False,
        )
        session.add(table)
        await session.flush()
        assert "s.t" in repr(table)

    async def test_unique_fqn_constraint(self, session: AsyncSession) -> None:
        from sqlalchemy.exc import IntegrityError

        t1 = MetaTable(
            schema_name="pub",
            table_name="dup",
            business_name="D1",
            description="D1",
            tenant_scoped=False,
        )
        t2 = MetaTable(
            schema_name="pub",
            table_name="dup",
            business_name="D2",
            description="D2",
            tenant_scoped=False,
        )
        session.add(t1)
        await session.flush()
        session.add(t2)
        with pytest.raises(IntegrityError):
            await session.flush()


@pytest.mark.usefixtures("apply_migrations")
class TestMetaColumnModel:
    async def test_create_column(self, session: AsyncSession) -> None:
        table = MetaTable(
            schema_name="sc",
            table_name="tc",
            business_name="B",
            description="D",
            tenant_scoped=True,
        )
        session.add(table)
        await session.flush()

        col = MetaColumn(
            table_id=table.id,
            column_name="my_col",
            data_type="text",
            description="A text column.",
            synonyms=["alias"],
            sample_values=["foo"],
        )
        session.add(col)
        await session.flush()

        assert col.id is not None
        assert col.is_active is True
        assert col.is_sensitive is False
        assert col.embedding is None

    async def test_repr(self, session: AsyncSession) -> None:
        table = MetaTable(
            schema_name="s2",
            table_name="t2",
            business_name="B",
            description="D",
            tenant_scoped=False,
        )
        session.add(table)
        await session.flush()

        col = MetaColumn(
            table_id=table.id,
            column_name="repr_col",
            data_type="int",
            description="D",
        )
        session.add(col)
        await session.flush()
        assert "repr_col" in repr(col)


@pytest.mark.usefixtures("apply_migrations")
class TestMetaExampleModel:
    async def test_create_example(self, session: AsyncSession) -> None:
        ex = MetaExample(
            nl_prompt="How many rows?",
            sql="SELECT COUNT(*) FROM t",
            tags=["count"],
        )
        session.add(ex)
        await session.flush()

        assert ex.id is not None
        assert ex.is_active is True
        assert ex.sql_dialect == "postgres"
        assert ex.embedding is None

    async def test_repr(self, session: AsyncSession) -> None:
        ex = MetaExample(
            nl_prompt="What is the total revenue?",
            sql="SELECT SUM(amount) FROM orders",
        )
        session.add(ex)
        await session.flush()
        assert "What is the total" in repr(ex)

    async def test_unique_prompt_constraint(self, session: AsyncSession) -> None:
        from sqlalchemy.exc import IntegrityError

        e1 = MetaExample(nl_prompt="Unique prompt.", sql="SELECT 1")
        e2 = MetaExample(nl_prompt="Unique prompt.", sql="SELECT 2")
        session.add(e1)
        await session.flush()
        session.add(e2)
        with pytest.raises(IntegrityError):
            await session.flush()
