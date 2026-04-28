"""Orchestration tests specifically for the chart stage of AskService."""
from __future__ import annotations

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.chart.schemas import BuiltChart, ChartPlan, FieldMapping
from app.config import Settings
from app.llm.schemas import LlmSqlGeneration, SqlGenerationResponse
from app.models.api import AskRequest
from app.orchestration.ask_service import AskService
from app.sql.schemas import QualifiedTableName

from tests.orchestration.conftest import TENANT_A
from tests.orchestration.fixtures.sample_retrieval_contexts import orders_retrieval

ORDERS_QTN = QualifiedTableName("public", "orders")

VALID_SQL = (
    "SELECT id, status, total_amount FROM public.orders "
    "WHERE tenant_id = :tenant_id LIMIT 100"
)


def _llm_ok(sql: str) -> LlmSqlGeneration:
    return LlmSqlGeneration(
        sql_generation=SqlGenerationResponse(sql=sql),
        model="gpt-4o",
        tokens_in=100,
        tokens_out=50,
        latency_ms=200,
        finish_reason="stop",
    )


def _active_table_record(schema: str = "public", table: str = "orders", scoped: bool = True):
    return SimpleNamespace(schema_name=schema, table_name=table, tenant_scoped=scoped)


def _make_service(
    mock_aoai_client,
    dummy_meta_session_factory,
    orch_warehouse_session_factory,
    settings: Settings,
) -> AskService:
    return AskService(
        aoai_client=mock_aoai_client,
        metadata_session_factory=dummy_meta_session_factory,
        warehouse_session_factory=orch_warehouse_session_factory,
        settings=settings,
    )


def _built_chart_fixture() -> BuiltChart:
    return BuiltChart(
        chart_type="bar",
        title="Orders by Status",
        summary="Three orders shown.",
        assumptions=[],
        echarts_option={"_aiChartType": "bar", "series": []},
        notes=[],
    )


# ── Tests ─────────────────────────────────────────────────────────────────────


@pytest.mark.usefixtures("orch_seed_warehouse")
class TestChartStageIntegration:
    @pytest.fixture(autouse=True)
    def _patches(
        self,
        mock_aoai_client,
        dummy_meta_session_factory,
        orch_warehouse_session_factory,
        test_settings,
    ):
        self.service = _make_service(
            mock_aoai_client,
            dummy_meta_session_factory,
            orch_warehouse_session_factory,
            test_settings,  # chart_planner_deployment is "" by default → heuristic
        )

    async def test_chart_populated_on_data_outcome(self, tenant_a_user):
        """When the pipeline returns data, result.chart must be set."""
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(VALID_SQL))),
        ):
            result = await self.service.ask(
                tenant_a_user,
                AskRequest(prompt="Show me all orders"),
                "req-chart-1",
            )

        assert result.outcome == "data"
        assert result.chart is not None
        assert result.chart.chart_type in (
            "bar", "stacked_bar", "line", "area", "pie", "kpi", "table", "scatter"
        )
        assert isinstance(result.chart.echarts_option, dict)
        assert isinstance(result.chart.summary, str)
        assert result.timings.chart_build_ms is not None
        assert result.timings.chart_build_ms >= 0

    async def test_chart_llm_chart_ms_zero_when_no_deployment(self, tenant_a_user):
        """When no chart planner deployment is configured, llm_chart_ms is 0."""
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(VALID_SQL))),
        ):
            result = await self.service.ask(
                tenant_a_user,
                AskRequest(prompt="Show me all orders"),
                "req-chart-2",
            )

        assert result.timings.llm_chart_ms == 0

    async def test_chart_no_model_used_chart_when_no_deployment(self, tenant_a_user):
        """Without LLM chart planner, model_used_chart is None."""
        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(VALID_SQL))),
        ):
            result = await self.service.ask(
                tenant_a_user,
                AskRequest(prompt="Show me all orders"),
                "req-chart-3",
            )

        assert result.model_used_chart is None

    async def test_chart_stage_uses_llm_when_deployment_configured(
        self, mock_aoai_client, dummy_meta_session_factory,
        orch_warehouse_session_factory, tenant_a_user, test_settings,
    ):
        """When a chart planner deployment is set, plan_chart is called."""
        from app.chart.schemas import PlannedChart

        fake_plan = ChartPlan(
            chart_type="bar",
            title="Orders",
            field_mapping=FieldMapping(x="status", y=["total_amount"]),
            summary="Summary.",
        )
        fake_planned = PlannedChart(
            plan=fake_plan,
            model_used="gpt-4o-chart",
            tokens_in=50,
            tokens_out=20,
            latency_ms=100,
            finish_reason="stop",
        )

        settings_with_chart = test_settings.model_copy(
            update={"azure_openai_chart_planner_deployment": "gpt-4o-chart"}
        )

        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(VALID_SQL))),
            patch("app.orchestration.ask_service.plan_chart", new=AsyncMock(return_value=fake_planned)),
        ):
            service = _make_service(
                mock_aoai_client, dummy_meta_session_factory,
                orch_warehouse_session_factory, settings_with_chart,
            )
            result = await service.ask(
                tenant_a_user,
                AskRequest(prompt="Show me all orders"),
                "req-chart-4",
            )

        assert result.outcome == "data"
        assert result.model_used_chart == "gpt-4o-chart"
        assert result.timings.llm_chart_ms is not None and result.timings.llm_chart_ms >= 0

    async def test_chart_planner_failure_falls_back_to_heuristic(
        self, mock_aoai_client, dummy_meta_session_factory,
        orch_warehouse_session_factory, tenant_a_user, test_settings,
    ):
        """If plan_chart raises, the pipeline still returns data with heuristic chart."""
        settings_with_chart = test_settings.model_copy(
            update={"azure_openai_chart_planner_deployment": "gpt-4o-chart"}
        )

        retrieval = orders_retrieval()
        active_tables = [_active_table_record()]

        with (
            patch("app.orchestration.ask_service.embed_text", new=AsyncMock(return_value=[0.1] * 1536)),
            patch("app.orchestration.ask_service.retrieve_context", new=AsyncMock(return_value=retrieval)),
            patch("app.orchestration.ask_service.list_active_tables", new=AsyncMock(return_value=active_tables)),
            patch("app.orchestration.ask_service.generate_sql", new=AsyncMock(return_value=_llm_ok(VALID_SQL))),
            patch(
                "app.orchestration.ask_service.plan_chart",
                new=AsyncMock(side_effect=RuntimeError("LLM timed out")),
            ),
        ):
            service = _make_service(
                mock_aoai_client, dummy_meta_session_factory,
                orch_warehouse_session_factory, settings_with_chart,
            )
            result = await service.ask(
                tenant_a_user,
                AskRequest(prompt="Show me all orders"),
                "req-chart-5",
            )

        assert result.outcome == "data"  # pipeline succeeded despite chart failure
        assert result.chart is not None  # heuristic fallback was used
        assert result.model_used_chart is None  # no LLM was used for chart

    async def test_chart_not_set_on_error_outcome(self, tenant_a_user):
        """On retrieval failure, result.chart is None."""
        with patch(
            "app.orchestration.ask_service.embed_text",
            new=AsyncMock(side_effect=RuntimeError("embed failed")),
        ):
            result = await self.service.ask(
                tenant_a_user,
                AskRequest(prompt="Show me orders"),
                "req-chart-6",
            )

        assert result.outcome == "error"
        assert result.chart is None
