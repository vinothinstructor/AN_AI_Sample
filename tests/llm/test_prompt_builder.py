"""Unit tests for app.llm.prompt_builder."""
from __future__ import annotations

import pytest

from app.llm.prompt_builder import (
    _render_examples_context,
    _render_schema_context,
    build_sql_generation_prompt,
)
from app.rag.schemas import ColumnContext, ExampleContext, RetrievalContext, TableContext


# ── Fixtures ──────────────────────────────────────────────────────────────────


def _col(
    name: str,
    *,
    required: bool = False,
    sensitive: bool = False,
    distance: float = 0.5,
) -> ColumnContext:
    return ColumnContext(
        table_id=1,
        schema_name="public",
        table_name="orders",
        column_name=name,
        data_type="text",
        description=f"The {name} field",
        synonyms=[],
        sample_values=[],
        is_sensitive=sensitive,
        is_filter_required=required,
        distance=distance,
    )


def _table(name: str = "orders", columns: list[ColumnContext] | None = None, *, tenant_scoped: bool = True) -> TableContext:
    return TableContext(
        table_id=1,
        schema_name="public",
        table_name=name,
        business_name=f"{name.capitalize()} Table",
        description=f"The {name} table",
        tenant_scoped=tenant_scoped,
        columns=columns or [_col("id"), _col("tenant_id", required=True), _col("status")],
    )


def _example(q: str = "How many orders?", sql: str | None = None) -> ExampleContext:
    return ExampleContext(
        id=1,
        nl_prompt=q,
        sql=sql or "SELECT COUNT(*) FROM public.orders WHERE tenant_id = :tenant_id",
        sql_dialect="postgres",
        tags=["aggregation"],
        difficulty="easy",
        distance=0.1,
    )


def _retrieval(
    tables: list[TableContext] | None = None,
    examples: list[ExampleContext] | None = None,
) -> RetrievalContext:
    return RetrievalContext(
        tables=tables if tables is not None else [_table()],
        examples=examples if examples is not None else [_example()],
        query="test query",
    )


# ── Schema context rendering ───────────────────────────────────────────────────


class TestRenderSchemaContext:
    def test_table_heading_rendered(self):
        ctx = _retrieval()
        out = _render_schema_context(ctx)
        assert "### public.orders — Orders Table" in out

    def test_required_filter_flag_rendered(self):
        ctx = _retrieval(tables=[_table(columns=[_col("tenant_id", required=True)])])
        out = _render_schema_context(ctx)
        assert "REQUIRED FILTER" in out

    def test_sensitive_flag_rendered(self):
        ctx = _retrieval(tables=[_table(columns=[_col("email", sensitive=True)])])
        out = _render_schema_context(ctx)
        assert "sensitive" in out

    def test_non_sensitive_no_flag(self):
        ctx = _retrieval(tables=[_table(columns=[_col("status")])])
        out = _render_schema_context(ctx)
        assert "sensitive" not in out

    def test_tenant_scoped_note_present(self):
        ctx = _retrieval(tables=[_table(tenant_scoped=True)])
        out = _render_schema_context(ctx)
        assert "Tenant-scoped: yes" in out

    def test_non_tenant_scoped_no_note(self):
        ctx = _retrieval(tables=[_table(tenant_scoped=False)])
        out = _render_schema_context(ctx)
        assert "Tenant-scoped" not in out

    def test_all_columns_appear(self):
        cols = [_col("id"), _col("status"), _col("amount")]
        ctx = _retrieval(tables=[_table(columns=cols)])
        out = _render_schema_context(ctx)
        for name in ("id", "status", "amount"):
            assert name in out

    def test_synonyms_rendered_when_present(self):
        col = _col("status")
        col = col.model_copy(update={"synonyms": ["state", "order_status"]})
        ctx = _retrieval(tables=[_table(columns=[col])])
        out = _render_schema_context(ctx)
        assert "state" in out

    def test_sample_values_rendered_when_present(self):
        col = _col("status")
        col = col.model_copy(update={"sample_values": ["pending", "completed"]})
        ctx = _retrieval(tables=[_table(columns=[col])])
        out = _render_schema_context(ctx)
        assert "pending" in out

    def test_multiple_tables_both_rendered(self):
        t1 = _table("orders")
        t2 = TableContext(
            table_id=2, schema_name="public", table_name="products",
            business_name="Products Table", description="desc", tenant_scoped=True,
            columns=[_col("id")],
        )
        ctx = _retrieval(tables=[t1, t2])
        out = _render_schema_context(ctx)
        assert "public.orders" in out
        assert "public.products" in out


# ── Examples context rendering ─────────────────────────────────────────────────


class TestRenderExamplesContext:
    def test_no_examples_returns_placeholder(self):
        ctx = _retrieval(examples=[])
        out = _render_examples_context(ctx)
        assert "No examples" in out

    def test_example_nl_prompt_rendered(self):
        ctx = _retrieval(examples=[_example("Show me pending orders")])
        out = _render_examples_context(ctx)
        assert "Q: Show me pending orders" in out

    def test_example_sql_in_code_fence(self):
        ctx = _retrieval(examples=[_example()])
        out = _render_examples_context(ctx)
        assert "```sql" in out

    def test_multiple_examples_all_rendered(self):
        examples = [_example(f"Question {i}") for i in range(3)]
        ctx = _retrieval(examples=examples)
        out = _render_examples_context(ctx)
        for i in range(3):
            assert f"Question {i}" in out


# ── build_sql_generation_prompt ────────────────────────────────────────────────


class TestBuildSqlGenerationPrompt:
    def test_returns_two_messages(self):
        ctx = _retrieval()
        msgs, _ = build_sql_generation_prompt("show me orders", ctx, tenant_id="abc")
        assert len(msgs) == 2

    def test_message_roles(self):
        ctx = _retrieval()
        msgs, _ = build_sql_generation_prompt("show me orders", ctx, tenant_id="abc")
        assert msgs[0]["role"] == "system"
        assert msgs[1]["role"] == "user"

    def test_user_message_contains_schema(self):
        ctx = _retrieval()
        msgs, _ = build_sql_generation_prompt("show me orders", ctx, tenant_id="abc")
        assert "public.orders" in msgs[1]["content"]

    def test_user_message_contains_question(self):
        ctx = _retrieval()
        msgs, _ = build_sql_generation_prompt("show me my data", ctx, tenant_id="abc")
        assert "show me my data" in msgs[1]["content"]

    def test_token_count_positive(self):
        ctx = _retrieval()
        _, count = build_sql_generation_prompt("show me orders", ctx, tenant_id="abc")
        assert count > 0

    def test_explicit_now_iso_injected(self):
        ctx = _retrieval()
        now = "2025-01-15T12:00:00+00:00"
        msgs, _ = build_sql_generation_prompt("q", ctx, tenant_id="abc", now_iso=now)
        combined = msgs[0]["content"] + msgs[1]["content"]
        assert now in combined

    def test_known_template_slots_are_resolved(self):
        """None of the named template placeholders should remain literal in the output."""
        ctx = _retrieval()
        msgs, _ = build_sql_generation_prompt("q", ctx, tenant_id="abc", now_iso="2025-01-01T00:00:00+00:00")
        combined = msgs[0]["content"] + msgs[1]["content"]
        for slot in ("{schema_context}", "{examples_context}", "{now_iso}", "{warehouse_dialect}", "{user_question}"):
            assert slot not in combined, f"Unresolved placeholder {slot!r} found in prompt"

    def test_budget_truncates_examples_before_columns(self):
        """When budget is tight, examples are dropped first; required columns survive."""
        required_col = _col("tenant_id", required=True)
        table = _table(columns=[required_col, _col("status")])
        # 30 large examples to inflate tokens
        examples = [_example(f"Q{i} " + "word " * 50) for i in range(30)]
        ctx = _retrieval(tables=[table], examples=examples)

        msgs_no_budget, full_tokens = build_sql_generation_prompt(
            "show me orders", ctx, tenant_id="abc", token_budget=999999
        )
        msgs_trimmed, trimmed_tokens = build_sql_generation_prompt(
            "show me orders", ctx, tenant_id="abc", token_budget=800
        )
        # Trimming reduced token count
        assert trimmed_tokens < full_tokens
        # Required-filter column still in schema context
        assert "tenant_id" in msgs_trimmed[1]["content"]

    def test_required_filter_columns_survive_column_trim(self):
        """Columns with is_filter_required=True are kept even when non-required columns are trimmed."""
        required_col = _col("tenant_id", required=True, distance=0.9)
        non_required_far_col = _col("notes", required=False, distance=0.9)
        table = _table(columns=[required_col, non_required_far_col])
        # Large examples to force example drop, then column trim
        examples = [_example(f"Q{i} " + "token " * 100) for i in range(40)]
        ctx = _retrieval(tables=[table], examples=examples)

        msgs, _ = build_sql_generation_prompt(
            "q", ctx, tenant_id="abc", token_budget=600
        )
        # Required column must still be present
        assert "tenant_id" in msgs[1]["content"]

    def test_close_distance_columns_survive_trim(self):
        """Columns with distance < 0.3 survive budget trimming even if not filter-required."""
        close_col = _col("status", required=False, distance=0.1)
        far_col = _col("notes", required=False, distance=0.9)
        table = _table(columns=[close_col, far_col])
        examples = [_example(f"Q{i} " + "word " * 100) for i in range(40)]
        ctx = _retrieval(tables=[table], examples=examples)

        msgs, _ = build_sql_generation_prompt(
            "q", ctx, tenant_id="abc", token_budget=600
        )
        # Close column should still appear; far column may be dropped
        assert "status" in msgs[1]["content"]
