from __future__ import annotations

import asyncio

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.rag.models import MetaColumn, MetaExample, MetaTable
from app.rag.schemas import ColumnContext, ExampleContext, RetrievalContext, TableContext


async def retrieve_relevant_columns(
    session: AsyncSession,
    query_embedding: list[float],
    settings: Settings,
) -> list[TableContext]:
    """
    Find the top-k most similar columns, then optionally expand to all sibling
    columns from matched tables.  Required-filter columns are always included
    for any table that appears in the result set.
    """
    # ── Step 1: vector ANN search ────────────────────────────────────────────
    # pgvector cosine distance: 0 = identical, 2 = opposite
    distance_col = MetaColumn.embedding.op("<=>")(query_embedding)  # type: ignore[attr-defined]

    ann_stmt = (
        select(
            MetaColumn,
            distance_col.label("distance"),
        )
        .where(
            MetaColumn.is_active.is_(True),
            MetaColumn.embedding.is_not(None),
            distance_col < settings.rag_distance_threshold,
        )
        .order_by(distance_col)
        .limit(settings.rag_column_top_k)
    )
    ann_rows = await session.execute(ann_stmt)
    ann_results: list[tuple[MetaColumn, float]] = [
        (row.MetaColumn, row.distance) for row in ann_rows
    ]

    if not ann_results:
        return []

    matched_table_ids = {col.table_id for col, _ in ann_results}
    distance_by_col_id = {col.id: dist for col, dist in ann_results}

    # ── Step 2: load tables ──────────────────────────────────────────────────
    tables_stmt = select(MetaTable).where(
        MetaTable.id.in_(matched_table_ids),
        MetaTable.is_active.is_(True),
    )
    tables_rows = await session.execute(tables_stmt)
    tables_by_id = {t.id: t for t in tables_rows.scalars().all()}

    # ── Step 3: optionally expand to sibling columns ─────────────────────────
    if settings.rag_include_sibling_columns:
        sibling_stmt = select(MetaColumn).where(
            MetaColumn.table_id.in_(matched_table_ids),
            MetaColumn.is_active.is_(True),
        )
        sibling_rows = await session.execute(sibling_stmt)
        all_columns_for_tables: list[MetaColumn] = list(sibling_rows.scalars().all())
    else:
        all_columns_for_tables = [col for col, _ in ann_results]

    # ── Step 4: always include required-filter columns ───────────────────────
    col_ids_included = {col.id for col in all_columns_for_tables}
    required_filter_stmt = select(MetaColumn).where(
        MetaColumn.table_id.in_(matched_table_ids),
        MetaColumn.is_active.is_(True),
        MetaColumn.is_filter_required.is_(True),
        MetaColumn.id.not_in(col_ids_included) if col_ids_included else False,  # type: ignore[arg-type]
    )
    required_rows = await session.execute(required_filter_stmt)
    extra_required = list(required_rows.scalars().all())
    all_columns_for_tables.extend(extra_required)

    # ── Step 5: group by table → TableContext ─────────────────────────────────
    cols_by_table: dict[int, list[MetaColumn]] = {}
    for col in all_columns_for_tables:
        cols_by_table.setdefault(col.table_id, []).append(col)

    table_contexts: list[TableContext] = []
    for table_id, columns in cols_by_table.items():
        table = tables_by_id.get(table_id)
        if table is None:
            continue

        col_contexts = [
            ColumnContext(
                table_id=table_id,
                schema_name=table.schema_name,
                table_name=table.table_name,
                column_name=col.column_name,
                data_type=col.data_type,
                description=col.description,
                synonyms=col.synonyms,
                sample_values=col.sample_values,
                is_sensitive=col.is_sensitive,
                is_filter_required=col.is_filter_required,
                # Sibling/required-filter columns get distance 0.0 (exact context)
                distance=distance_by_col_id.get(col.id, 0.0),
            )
            for col in sorted(columns, key=lambda c: c.id)
        ]

        table_contexts.append(
            TableContext(
                table_id=table_id,
                schema_name=table.schema_name,
                table_name=table.table_name,
                business_name=table.business_name,
                description=table.description,
                tenant_scoped=table.tenant_scoped,
                columns=col_contexts,
            )
        )

    return sorted(table_contexts, key=lambda t: t.table_id)


async def retrieve_relevant_examples(
    session: AsyncSession,
    query_embedding: list[float],
    settings: Settings,
) -> list[ExampleContext]:
    """Return the top-k most similar NL→SQL examples."""
    distance_col = MetaExample.embedding.op("<=>")(query_embedding)  # type: ignore[attr-defined]

    stmt = (
        select(MetaExample, distance_col.label("distance"))
        .where(
            MetaExample.is_active.is_(True),
            MetaExample.embedding.is_not(None),
            distance_col < settings.rag_distance_threshold,
        )
        .order_by(distance_col)
        .limit(settings.rag_example_top_k)
    )
    rows = await session.execute(stmt)

    return [
        ExampleContext(
            id=row.MetaExample.id,
            nl_prompt=row.MetaExample.nl_prompt,
            sql=row.MetaExample.sql,
            sql_dialect=row.MetaExample.sql_dialect,
            tags=row.MetaExample.tags,
            difficulty=row.MetaExample.difficulty,
            distance=row.distance,
        )
        for row in rows
    ]


async def retrieve_context(
    session: AsyncSession,
    query: str,
    query_embedding: list[float],
    settings: Settings,
) -> RetrievalContext:
    """Run column and example retrieval in parallel and return a unified context."""
    tables, examples = await asyncio.gather(
        retrieve_relevant_columns(session, query_embedding, settings),
        retrieve_relevant_examples(session, query_embedding, settings),
    )
    return RetrievalContext(tables=tables, examples=examples, query=query)
