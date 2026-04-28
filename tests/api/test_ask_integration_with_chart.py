"""HTTP integration tests — chart fields in POST /api/v1/ask responses."""
from __future__ import annotations

import os
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.chart.schemas import BuiltChart, FieldMapping
from app.orchestration.schemas import AskPipelineResult, PipelineTimings, TokenUsage
from app.sql.schemas import ExecutedColumn, ExecutionResult
from tests.fixtures.keys import (
    TEST_AUDIENCE,
    TEST_ISSUER,
    TEST_KID,
    _JWKS,
    _PRIVATE_KEY,
    make_token,
)

JWKS_URI = f"{TEST_ISSUER}/.well-known/jwks.json"
ASK_URL = "/api/v1/ask"
TENANT_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"


def _make_token(tenant_id: str = TENANT_ID, **kwargs: Any) -> str:
    return make_token(
        _PRIVATE_KEY, kid=TEST_KID, issuer=TEST_ISSUER, audience=TEST_AUDIENCE,
        tenant_id=tenant_id, **kwargs,
    )


def _exec_result() -> ExecutionResult:
    return ExecutionResult(
        columns=[ExecutedColumn(name="region", type="string"), ExecutedColumn(name="revenue", type="number")],
        rows=[{"region": "North", "revenue": 1200}, {"region": "South", "revenue": 950}],
        row_count=2,
        truncated=False,
        execution_ms=5,
        sql_executed="SELECT region, revenue FROM sales WHERE tenant_id = :tenant_id",
    )


def _built_chart(chart_type: str = "bar") -> BuiltChart:
    return BuiltChart(
        chart_type=chart_type,  # type: ignore[arg-type]
        title="Revenue by Region",
        summary="Two regions shown.",
        assumptions=[],
        echarts_option={
            "title": {"text": "Revenue by Region"},
            "series": [{"type": "bar", "data": [1200, 950]}],
        },
        notes=["A note from the chart builder."],
    )


def _data_result_with_chart() -> AskPipelineResult:
    return AskPipelineResult(
        outcome="data",
        data=_exec_result(),
        sql="SELECT region, revenue FROM sales WHERE tenant_id = :tenant_id",
        assumptions=["Assumed last 30 days."],
        timings=PipelineTimings(
            retrieval_ms=10,
            llm_ms=200,
            execution_ms=5,
            llm_chart_ms=120,
            chart_build_ms=2,
            total_ms=350,
        ),
        model_used="gpt-4o",
        model_used_chart="gpt-4o-chart",
        tokens=TokenUsage(prompt=100, completion=50, total=150),
        chart=_built_chart(),
    )


def _data_result_no_chart() -> AskPipelineResult:
    return AskPipelineResult(
        outcome="data",
        data=_exec_result(),
        sql="SELECT region, revenue FROM sales WHERE tenant_id = :tenant_id",
        assumptions=[],
        timings=PipelineTimings(retrieval_ms=10, llm_ms=200, execution_ms=5, total_ms=250),
        model_used="gpt-4o",
        tokens=TokenUsage(prompt=100, completion=50, total=150),
        chart=None,
    )


@pytest.fixture
def ask_app(mock_jwks_response):
    os.environ.update({
        "ANALYTICS_AI_ENVIRONMENT": "local",
        "ANALYTICS_AI_KEYCLOAK_JWKS_URI": JWKS_URI,
        "ANALYTICS_AI_KEYCLOAK_ISSUER": TEST_ISSUER,
        "ANALYTICS_AI_KEYCLOAK_AUDIENCE": TEST_AUDIENCE,
    })

    from app.auth.keycloak import KeycloakValidator
    from app.config import get_settings
    from app.logging_config import configure_logging
    from app.main import create_app

    get_settings.cache_clear()
    settings = get_settings()
    configure_logging(settings)

    _app = create_app(settings)
    _app.state.startup_complete = True
    _app.state.aoai_client = MagicMock()
    _app.state.warehouse_db_engine = MagicMock()
    _app.state.metadata_db_engine = MagicMock()

    validator = KeycloakValidator(
        jwks_uri=JWKS_URI, issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE, clock_skew_seconds=30,
    )
    _app.state.keycloak_validator = validator
    return _app


@pytest.fixture
async def ask_client(ask_app) -> AsyncClient:
    async with AsyncClient(transport=ASGITransport(app=ask_app), base_url="http://test") as c:
        yield c


def _auth_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {_make_token()}"}


class TestChartInApiResponse:
    async def test_data_response_includes_chart_spec(self, ask_client: AsyncClient):
        """chart_spec is populated in the response when outcome=data."""
        mock_service = AsyncMock()
        mock_service.ask.return_value = _data_result_with_chart()

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show revenue by region"},
                headers=_auth_headers(),
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "data"
        assert body["chart_spec"] is not None
        assert body["chart_spec"]["title"]["text"] == "Revenue by Region"

    async def test_data_response_includes_chart_type(self, ask_client: AsyncClient):
        """chart_type field is populated from the BuiltChart."""
        mock_service = AsyncMock()
        mock_service.ask.return_value = _data_result_with_chart()

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show revenue by region"},
                headers=_auth_headers(),
            )

        body = resp.json()
        assert body["chart_type"] == "bar"

    async def test_data_response_includes_summary(self, ask_client: AsyncClient):
        """summary field is populated from the BuiltChart."""
        mock_service = AsyncMock()
        mock_service.ask.return_value = _data_result_with_chart()

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show revenue"},
                headers=_auth_headers(),
            )

        body = resp.json()
        assert body["summary"] == "Two regions shown."

    async def test_data_response_includes_notes(self, ask_client: AsyncClient):
        """notes list is forwarded from the BuiltChart."""
        mock_service = AsyncMock()
        mock_service.ask.return_value = _data_result_with_chart()

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show revenue"},
                headers=_auth_headers(),
            )

        body = resp.json()
        assert body["notes"] == ["A note from the chart builder."]

    async def test_data_response_chart_fields_null_when_no_chart(self, ask_client: AsyncClient):
        """When chart is None, chart_spec and chart_type are null in the response."""
        mock_service = AsyncMock()
        mock_service.ask.return_value = _data_result_no_chart()

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show revenue"},
                headers=_auth_headers(),
            )

        body = resp.json()
        assert body["chart_spec"] is None
        assert body["chart_type"] is None
        assert body["summary"] is None
        assert body["notes"] == []

    async def test_data_response_includes_chart_timings(self, ask_client: AsyncClient):
        """llm_chart_ms and chart_build_ms are included in the timings object."""
        mock_service = AsyncMock()
        mock_service.ask.return_value = _data_result_with_chart()

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show revenue"},
                headers=_auth_headers(),
            )

        body = resp.json()
        timings = body["timings"]
        assert timings["llm_chart_ms"] == 120
        assert timings["chart_build_ms"] == 2

    async def test_clarification_response_has_no_chart(self, ask_client: AsyncClient):
        """Clarification responses never include chart_spec."""
        from app.orchestration.schemas import AskPipelineResult, PipelineTimings

        clarification = AskPipelineResult(
            outcome="clarification",
            clarification_question="Which time range?",
            timings=PipelineTimings(retrieval_ms=10, total_ms=10),
        )
        mock_service = AsyncMock()
        mock_service.ask.return_value = clarification

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show me data"},
                headers=_auth_headers(),
            )

        body = resp.json()
        assert body["type"] == "clarification"
        assert body.get("chart_spec") is None

    async def test_table_chart_type_in_response(self, ask_client: AsyncClient):
        """Table chart type is correctly surfaced in the response."""
        mock_service = AsyncMock()
        mock_service.ask.return_value = AskPipelineResult(
            outcome="data",
            data=_exec_result(),
            sql="SELECT 1",
            assumptions=[],
            timings=PipelineTimings(retrieval_ms=5, total_ms=10),
            chart=BuiltChart(
                chart_type="table",
                title="Data",
                summary="Raw table.",
                assumptions=[],
                echarts_option={"_aiChartType": "table", "columns": [], "rows": []},
                notes=[],
            ),
        )

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show raw data"},
                headers=_auth_headers(),
            )

        body = resp.json()
        assert body["chart_type"] == "table"
        assert body["chart_spec"]["_aiChartType"] == "table"
