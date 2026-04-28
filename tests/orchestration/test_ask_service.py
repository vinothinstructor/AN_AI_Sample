"""Orchestration tests for AskService — real warehouse DB, mocked LLM and metadata."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.llm.chat import LlmContentFilterError, LlmMalformedResponseError
from app.llm.schemas import LlmSqlGeneration, SqlGenerationResponse
from app.models.api import AskRequest
from app.orchestration.ask_service import AskService
from app.sql.schemas import QualifiedTableName

from tests.orchestration.conftest import TENANT_A, TENANT_B
from tests.orchestration.fixtures.sample_retrieval_contexts import orders_retrieval, empty_retrieval

# ── Shared LLM response helpers ────────────────────────────────────────────────

ORDERS_QTN = QualifiedTableName("public", "orders")


def _llm_ok(sql: str) -> LlmSqlGeneration:
    return LlmSqlGeneration(
        sql_generation=SqlGenerationResponse(sql=sql),
        model="gpt-4o",
        tokens_in=100,
        tokens_out=50,
        latency_ms=200,
        finish_reason="stop",
    )


def _llm_clarification(q: str = "What time range?") -> LlmSqlGeneration:
    return LlmSqlGeneration(
        sql_generation=SqlGenerationResponse(needs_clarification=True, clarification_question=q),
        model="gpt-4o",
        tokens_in=80,
        tokens_out=30,
        latency_ms=150,
        finish_reason="stop",
    )


def _llm_out_of_scope() -> LlmSqlGeneration:
    return LlmSqlGeneration(
        sql_generation=SqlGenerationResponse(is_out_of_scope=True),
        model="gpt-4o",
        tokens_in=60,
        tokens_out=20,
        latency_ms=100,
        finish_reason="stop",
    )


def _active_table_record(schema: str = "public", table: str = "orders", scoped: bool = True):
    return SimpleNamespace(schema_name=schema, table_name=table, tenant_scoped=scoped)


VALID_SQL = "SELECT id, status, total_amount FROM public.orders WHERE tenant_id = :tenant_id LIMIT 100"
COUNT_SQL = "SELECT COUNT(*) AS cnt FROM public.orders WHERE tenant_id = :tenant_id"


# ── Helpers ────────────────────────────────────────────────────────────────────


def _make_service(
    mock_aoai_client,
    dummy_meta_session_factory,
    orch_warehouse_session_factory,
    test_settings,
) -> AskService:
    return AskService(
        aoai_client=mock_aoai_client,
        metadata_session_factory=dummy_meta_session_factory,
        warehouse_session_factory=orch_warehouse_session_factory,
        settings=test_settings,
    )


# ── Test class ────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("orch_seed_warehouse")
class TestAskService:
    @pytest.fixture(autouse=True)
    def _patches(self, mock_aoai_client, dummy_meta_session_factory, orch_warehouse_session_factory, test_settings):
        """Wire up the service with standard patches applied via context."""
        self.service = _make_service(
            mock_aoai_client, dummy_meta_session_factory, orch_warehouse_session_factory, test_settings
        )

    # ── Happy path ──────────────────────────────────────────────────────────

    async def test_happy_path_returns_data(self, tenant_a_user):
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(VALID_SQL))),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Show me orders"), "req-1")

        assert result.outcome == "data"
        assert result.data is not None
        assert result.data.row_count == 3  # TENANT_A has 3 rows in seed data
        assert result.sql is not None

    async def test_happy_path_aggregation(self, tenant_a_user):
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(COUNT_SQL))),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Count orders"), "req-2")

        assert result.outcome == "data"
        assert result.data.row_count == 1
        assert result.data.rows[0]["cnt"] == 3

    # ── Non-SQL outcomes ────────────────────────────────────────────────────

    async def test_llm_clarification_outcome(self, tenant_a_user):
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_clarification())),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Ambiguous question"), "req-3")

        assert result.outcome == "clarification"
        assert result.clarification_question == "What time range?"

    async def test_llm_out_of_scope_outcome(self, tenant_a_user):
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_out_of_scope())),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="What is the weather?"), "req-4")

        assert result.outcome == "out_of_scope"

    # ── No retrieval context ────────────────────────────────────────────────

    async def test_empty_retrieval_short_circuits_to_clarification(self, tenant_a_user):
        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=empty_retrieval())),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=[])),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Unknown topic"), "req-5")

        assert result.outcome == "clarification"
        assert result.clarification_question is not None

    # ── Validation retry ────────────────────────────────────────────────────

    async def test_validation_retry_success(self, tenant_a_user):
        """First SQL fails validation (uses SELECT *), second is valid → data outcome."""
        bad_sql = "SELECT * FROM public.orders WHERE tenant_id = :tenant_id"
        good_sql = VALID_SQL
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        call_count = 0

        async def _llm_side_effect(*args, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return _llm_ok(bad_sql)
            return _llm_ok(good_sql)

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(side_effect=_llm_side_effect)),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Show orders"), "req-6")

        assert result.outcome == "data"
        assert call_count == 2

    async def test_validation_retry_still_fails_returns_error(self, tenant_a_user):
        """Both SQL attempts fail validation → error outcome."""
        bad_sql = "SELECT * FROM public.orders WHERE tenant_id = :tenant_id"
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(bad_sql))),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Show orders"), "req-7")

        assert result.outcome == "error"

    # ── Hallucinated table ──────────────────────────────────────────────────

    async def test_hallucinated_table_validation_fails(self, tenant_a_user):
        """LLM references a table not in the allow-list → validation rejects → error."""
        hallucinated_sql = (
            "SELECT id FROM public.secret_data WHERE tenant_id = :tenant_id LIMIT 100"
        )
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]  # only orders is allowed

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(hallucinated_sql))),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Show orders"), "req-8")

        assert result.outcome == "error"

    # ── Tenant isolation ────────────────────────────────────────────────────

    async def test_tenant_a_sees_only_own_rows(self, tenant_a_user):
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(VALID_SQL))),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Show orders"), "req-9")

        assert result.outcome == "data"
        assert result.data.row_count == 3
        tenant_ids = {row["tenant_id"] for row in result.data.rows}
        # All rows must belong to TENANT_A (as UUID str)
        assert all(str(tid).replace("-", "") == TENANT_A.replace("-", "") or str(tid) == TENANT_A for tid in tenant_ids)

    async def test_tenant_b_sees_only_own_rows(self, tenant_b_user):
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(VALID_SQL))),
        ):
            result = await self.service.ask(tenant_b_user, AskRequest(prompt="Show orders"), "req-10")

        assert result.outcome == "data"
        assert result.data.row_count == 1  # TENANT_B has 1 row

    async def test_tenant_a_and_b_rows_disjoint(self, tenant_a_user, tenant_b_user):
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        id_sql = "SELECT id FROM public.orders WHERE tenant_id = :tenant_id LIMIT 100"

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(id_sql))),
        ):
            result_a = await self.service.ask(tenant_a_user, AskRequest(prompt="Show orders"), "req-11a")
            result_b = await self.service.ask(tenant_b_user, AskRequest(prompt="Show orders"), "req-11b")

        ids_a = {str(r["id"]) for r in result_a.data.rows}
        ids_b = {str(r["id"]) for r in result_b.data.rows}
        assert ids_a.isdisjoint(ids_b), "Tenant rows must not overlap"

    # ── LLM error propagation ───────────────────────────────────────────────

    async def test_llm_malformed_response_returns_error(self, tenant_a_user):
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql",
                  new=AsyncMock(side_effect=LlmMalformedResponseError("bad", "raw"))),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Show orders"), "req-12")

        assert result.outcome == "error"

    async def test_llm_content_filter_returns_error(self, tenant_a_user):
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql",
                  new=AsyncMock(side_effect=LlmContentFilterError("filtered"))),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Show orders"), "req-13")

        assert result.outcome == "error"

    # ── Retrieval failure ───────────────────────────────────────────────────

    async def test_retrieval_failure_returns_error(self, tenant_a_user):
        with (
            patch("app.orchestration.ask_service.embed_text",
                  new=AsyncMock(side_effect=RuntimeError("embed failed"))),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Show orders"), "req-14")

        assert result.outcome == "error"
        assert result.error_code == "retrieval_failed"

    # ── Timings populated ───────────────────────────────────────────────────

    async def test_timings_populated_on_data_outcome(self, tenant_a_user):
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(VALID_SQL))),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Show orders"), "req-15")

        assert result.timings.retrieval_ms >= 0
        assert result.timings.llm_ms is not None and result.timings.llm_ms >= 0
        assert result.timings.execution_ms is not None and result.timings.execution_ms >= 0
        assert result.timings.total_ms > 0

    async def test_token_usage_populated_on_data_outcome(self, tenant_a_user):
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(VALID_SQL))),
        ):
            result = await self.service.ask(tenant_a_user, AskRequest(prompt="Show orders"), "req-16")

        assert result.tokens is not None
        assert result.tokens.prompt == 100
        assert result.tokens.completion == 50
        assert result.tokens.total == 150
