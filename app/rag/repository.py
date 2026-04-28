from __future__ import annotations

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.models import MetaColumn, MetaExample, MetaTable
from app.rag.schemas import ColumnSchema, ExampleSchema, TableSchema


# ── MetaTable ─────────────────────────────────────────────────────────────────


async def upsert_table(session: AsyncSession, schema: TableSchema) -> MetaTable:
    stmt = (
        insert(MetaTable)
        .values(
            schema_name=schema.schema_name,
            table_name=schema.table_name,
            business_name=schema.business_name,
            description=schema.description,
            tenant_scoped=schema.tenant_scoped,
            is_active=schema.is_active,
        )
        .on_conflict_do_update(
            constraint="uq_meta_tables_fqn",
            set_={
                "business_name": schema.business_name,
                "description": schema.description,
                "tenant_scoped": schema.tenant_scoped,
                "is_active": schema.is_active,
            },
        )
        .returning(MetaTable)
    )
    row = await session.execute(stmt)
    return row.scalar_one()


async def list_active_tables(session: AsyncSession) -> list[MetaTable]:
    result = await session.execute(select(MetaTable).where(MetaTable.is_active.is_(True)))
    return list(result.scalars().all())


async def deactivate_missing_tables(
    session: AsyncSession, present_fqns: set[tuple[str, str]]
) -> int:
    """Mark tables is_active=false when absent from the YAML source."""
    rows = await session.execute(
        select(MetaTable).where(MetaTable.is_active.is_(True))
    )
    deactivated = 0
    for table in rows.scalars().all():
        if (table.schema_name, table.table_name) not in present_fqns:
            table.is_active = False
            session.add(table)
            deactivated += 1
    return deactivated


# ── MetaColumn ────────────────────────────────────────────────────────────────


async def upsert_column(
    session: AsyncSession, table_id: int, schema: ColumnSchema
) -> MetaColumn:
    stmt = (
        insert(MetaColumn)
        .values(
            table_id=table_id,
            column_name=schema.column_name,
            data_type=schema.data_type,
            description=schema.description,
            synonyms=schema.synonyms,
            sample_values=schema.sample_values,
            is_sensitive=schema.is_sensitive,
            is_filter_required=schema.is_filter_required,
            is_active=schema.is_active,
        )
        .on_conflict_do_update(
            constraint="uq_meta_columns_table_col",
            set_={
                "data_type": schema.data_type,
                "description": schema.description,
                "synonyms": schema.synonyms,
                "sample_values": schema.sample_values,
                "is_sensitive": schema.is_sensitive,
                "is_filter_required": schema.is_filter_required,
                "is_active": schema.is_active,
            },
        )
        .returning(MetaColumn)
    )
    row = await session.execute(stmt)
    return row.scalar_one()


async def deactivate_missing_columns(
    session: AsyncSession, table_id: int, present_names: set[str]
) -> int:
    rows = await session.execute(
        select(MetaColumn).where(
            MetaColumn.table_id == table_id,
            MetaColumn.is_active.is_(True),
        )
    )
    deactivated = 0
    for col in rows.scalars().all():
        if col.column_name not in present_names:
            col.is_active = False
            session.add(col)
            deactivated += 1
    return deactivated


async def update_column_embedding(
    session: AsyncSession,
    column_id: int,
    embedding: list[float],
    source_hash: str,
) -> None:
    await session.execute(
        update(MetaColumn)
        .where(MetaColumn.id == column_id)
        .values(embedding=embedding, embedding_source_hash=source_hash)
    )


# ── MetaExample ───────────────────────────────────────────────────────────────


async def upsert_example(session: AsyncSession, schema: ExampleSchema) -> MetaExample:
    stmt = (
        insert(MetaExample)
        .values(
            nl_prompt=schema.nl_prompt,
            sql=schema.sql,
            sql_dialect=schema.sql_dialect,
            tags=schema.tags,
            difficulty=schema.difficulty,
            is_active=schema.is_active,
        )
        .on_conflict_do_update(
            constraint="uq_meta_examples_nl_prompt",
            set_={
                "sql": schema.sql,
                "sql_dialect": schema.sql_dialect,
                "tags": schema.tags,
                "difficulty": schema.difficulty,
                "is_active": schema.is_active,
            },
        )
        .returning(MetaExample)
    )
    row = await session.execute(stmt)
    return row.scalar_one()


async def deactivate_missing_examples(
    session: AsyncSession, present_prompts: set[str]
) -> int:
    rows = await session.execute(
        select(MetaExample).where(MetaExample.is_active.is_(True))
    )
    deactivated = 0
    for ex in rows.scalars().all():
        if ex.nl_prompt not in present_prompts:
            ex.is_active = False
            session.add(ex)
            deactivated += 1
    return deactivated


async def update_example_embedding(
    session: AsyncSession,
    example_id: int,
    embedding: list[float],
    source_hash: str,
) -> None:
    await session.execute(
        update(MetaExample)
        .where(MetaExample.id == example_id)
        .values(embedding=embedding, embedding_source_hash=source_hash)
    )


# ── Aggregate counts ──────────────────────────────────────────────────────────


async def count_active_metadata(session: AsyncSession) -> dict[str, int]:
    """Returns counts of active rows — used by the health check."""
    from sqlalchemy import func

    tables_count = await session.scalar(
        select(func.count()).where(MetaTable.is_active.is_(True))
    )
    columns_count = await session.scalar(
        select(func.count()).where(MetaColumn.is_active.is_(True))
    )
    examples_count = await session.scalar(
        select(func.count()).where(MetaExample.is_active.is_(True))
    )
    return {
        "tables": int(tables_count or 0),
        "columns": int(columns_count or 0),
        "examples": int(examples_count or 0),
    }
