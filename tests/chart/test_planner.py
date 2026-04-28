"""Tests for plan_chart (LLM-based chart planner)."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import pytest
from openai import AsyncAzureOpenAI

from app.chart.errors import (
    ChartPlanInvalidMappingError,
    ChartPlannerContentFilterError,
    ChartPlannerFailedError,
)
from app.chart.planner import plan_chart
from tests.chart.conftest import make_result

# ── Shared test data ──────────────────────────────────────────────────────────

_BAR_RESULT = make_result(
    [("region", "string"), ("revenue", "number")],
    [{"region": "North", "revenue": 1200}, {"region": "South", "revenue": 950}],
)

_VALID_PLAN_JSON = json.dumps({
    "chart_type": "bar",
    "title": "Revenue by Region",
    "field_mapping": {
        "x": "region",
        "y": ["revenue"],
        "series_by": None,
        "label": None,
        "value": None,
        "category": None,
        "color_by": None,
    },
    "summary": "Two regions shown.",
    "assumptions": [],
    "confidence": "high",
})


def _make_client() -> AsyncAzureOpenAI:
    return AsyncAzureOpenAI(
        api_key="test-key",
        azure_endpoint="https://test.openai.azure.com",
        api_version="2024-10-21",
    )


# ── Tests ─────────────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_plan_chart_success() -> None:
    mock_resp = (_VALID_PLAN_JSON, "gpt-4", "stop", 100, 80)
    with patch("app.chart.planner._call_api", new=AsyncMock(return_value=mock_resp)):
        planned = await plan_chart(
            client=_make_client(),
            user_prompt="revenue by region",
            execution_result=_BAR_RESULT,
            model_deployment="gpt-4",
        )
    assert planned.plan.chart_type == "bar"
    assert planned.plan.title == "Revenue by Region"
    assert planned.tokens_in == 100
    assert planned.tokens_out == 80
    assert planned.model_used == "gpt-4"
    assert planned.finish_reason == "stop"


@pytest.mark.asyncio
async def test_plan_chart_content_filter_raises() -> None:
    mock_resp = ("", "gpt-4", "content_filter", 50, 0)
    with patch("app.chart.planner._call_api", new=AsyncMock(return_value=mock_resp)):
        with pytest.raises(ChartPlannerContentFilterError):
            await plan_chart(
                client=_make_client(),
                user_prompt="show revenue",
                execution_result=_BAR_RESULT,
                model_deployment="gpt-4",
            )


@pytest.mark.asyncio
async def test_plan_chart_malformed_then_retry_succeeds() -> None:
    call_count = 0

    async def _mock(*args, **kwargs):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            return ("not-json{{{{", "gpt-4", "stop", 50, 20)
        return (_VALID_PLAN_JSON, "gpt-4", "stop", 60, 40)

    with patch("app.chart.planner._call_api", new=_mock):
        planned = await plan_chart(
            client=_make_client(),
            user_prompt="revenue by region",
            execution_result=_BAR_RESULT,
            model_deployment="gpt-4",
        )
    assert call_count == 2
    assert planned.plan.chart_type == "bar"
    assert planned.tokens_in == 110   # 50 + 60
    assert planned.tokens_out == 60   # 20 + 40


@pytest.mark.asyncio
async def test_plan_chart_malformed_both_attempts_raises() -> None:
    mock_resp = ("still-bad{{{", "gpt-4", "stop", 10, 5)
    with patch("app.chart.planner._call_api", new=AsyncMock(return_value=mock_resp)):
        with pytest.raises(ChartPlannerFailedError, match="Invalid plan after 2 attempts"):
            await plan_chart(
                client=_make_client(),
                user_prompt="revenue",
                execution_result=_BAR_RESULT,
                model_deployment="gpt-4",
            )


@pytest.mark.asyncio
async def test_plan_chart_unknown_column_raises() -> None:
    bad_plan = json.dumps({
        "chart_type": "bar",
        "title": "Bad Plan",
        "field_mapping": {
            "x": "nonexistent_col",
            "y": ["revenue"],
            "series_by": None, "label": None, "value": None,
            "category": None, "color_by": None,
        },
        "summary": ".",
        "assumptions": [],
        "confidence": "high",
    })
    mock_resp = (bad_plan, "gpt-4", "stop", 10, 5)
    with patch("app.chart.planner._call_api", new=AsyncMock(return_value=mock_resp)):
        with pytest.raises(ChartPlanInvalidMappingError) as exc_info:
            await plan_chart(
                client=_make_client(),
                user_prompt="revenue",
                execution_result=_BAR_RESULT,
                model_deployment="gpt-4",
            )
    assert "nonexistent_col" in exc_info.value.unknown_columns


@pytest.mark.asyncio
async def test_plan_chart_user_override_enforced() -> None:
    # LLM returns bar but we requested line — override must be enforced
    bar_plan = json.dumps({
        "chart_type": "bar",
        "title": "Revenue by Region",
        "field_mapping": {
            "x": "region", "y": ["revenue"],
            "series_by": None, "label": None, "value": None,
            "category": None, "color_by": None,
        },
        "summary": ".", "assumptions": [], "confidence": "high",
    })
    mock_resp = (bar_plan, "gpt-4", "stop", 10, 5)
    with patch("app.chart.planner._call_api", new=AsyncMock(return_value=mock_resp)):
        planned = await plan_chart(
            client=_make_client(),
            user_prompt="show as a line chart",
            execution_result=_BAR_RESULT,
            model_deployment="gpt-4",
            user_chart_override="line",
        )
    assert planned.plan.chart_type == "line"


@pytest.mark.asyncio
async def test_plan_chart_grounding_strips_hallucinated_number() -> None:
    # Summary mentions "5000" which doesn't appear in the 2-row result
    hallucinated_plan = json.dumps({
        "chart_type": "bar",
        "title": "Revenue",
        "field_mapping": {
            "x": "region", "y": ["revenue"],
            "series_by": None, "label": None, "value": None,
            "category": None, "color_by": None,
        },
        "summary": "The total is 5000 across all regions.",
        "assumptions": [],
        "confidence": "high",
    })
    mock_resp = (hallucinated_plan, "gpt-4", "stop", 10, 5)
    with patch("app.chart.planner._call_api", new=AsyncMock(return_value=mock_resp)):
        planned = await plan_chart(
            client=_make_client(),
            user_prompt="show revenue",
            execution_result=_BAR_RESULT,
            model_deployment="gpt-4",
        )
    # "5000" is not in the data (1200 and 950) → replaced with "several"
    assert "5000" not in planned.plan.summary
    assert "several" in planned.plan.summary
