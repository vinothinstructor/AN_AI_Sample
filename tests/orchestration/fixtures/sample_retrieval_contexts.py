"""Factory functions for RetrievalContext objects used in orchestration tests."""
from __future__ import annotations

from app.rag.schemas import ColumnContext, ExampleContext, RetrievalContext, TableContext

ORDERS_SCHEMA = "public"
ORDERS_TABLE = "orders"
TENANT_A = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"


def _col(
    name: str,
    dtype: str = "text",
    *,
    required: bool = False,
    sensitive: bool = False,
    distance: float = 0.2,
) -> ColumnContext:
    return ColumnContext(
        table_id=1,
        schema_name=ORDERS_SCHEMA,
        table_name=ORDERS_TABLE,
        column_name=name,
        data_type=dtype,
        description=f"The {name} field on orders",
        synonyms=[],
        sample_values=[],
        is_sensitive=sensitive,
        is_filter_required=required,
        distance=distance,
    )


def _orders_table() -> TableContext:
    return TableContext(
        table_id=1,
        schema_name=ORDERS_SCHEMA,
        table_name=ORDERS_TABLE,
        business_name="Orders",
        description="Customer orders placed in the system",
        tenant_scoped=True,
        columns=[
            _col("id", "uuid"),
            _col("tenant_id", "uuid", required=True),
            _col("status", "text"),
            _col("total_amount", "numeric"),
            _col("created_at", "timestamptz"),
        ],
    )


def _count_example() -> ExampleContext:
    return ExampleContext(
        id=1,
        nl_prompt="How many orders are there?",
        sql="SELECT COUNT(*) AS cnt FROM public.orders WHERE tenant_id = :tenant_id",
        sql_dialect="postgres",
        tags=["aggregation"],
        difficulty="easy",
        distance=0.05,
    )


def orders_retrieval(query: str = "show me orders") -> RetrievalContext:
    """Standard retrieval context for the public.orders table."""
    return RetrievalContext(
        tables=[_orders_table()],
        examples=[_count_example()],
        query=query,
    )


def empty_retrieval(query: str = "unrelated query") -> RetrievalContext:
    """Empty retrieval context — no tables or examples found."""
    return RetrievalContext(tables=[], examples=[], query=query)
