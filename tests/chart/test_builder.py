"""Tests for build_chart (deterministic ECharts option builder)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from deepdiff import DeepDiff

from app.chart.builder import build_chart
from app.chart.schemas import ChartPlan, FieldMapping

_GOLDEN_DIR = Path(__file__).parent / "fixtures" / "golden_echarts"


def _golden(name: str) -> dict:
    return json.loads((_GOLDEN_DIR / name).read_text())


# ── Golden fixture tests ──────────────────────────────────────────────────────


def test_build_bar_matches_golden(bar_result) -> None:
    plan = ChartPlan(
        chart_type="bar",
        title="Revenue by Region",
        field_mapping=FieldMapping(x="region", y=["revenue"]),
        summary="Revenue across 3 regions.",
    )
    built = build_chart(plan, bar_result)
    diff = DeepDiff(built.echarts_option, _golden("bar_region_revenue.json"), ignore_order=True)
    assert not diff, f"Golden mismatch: {diff}"


def test_build_kpi_matches_golden(kpi_result) -> None:
    plan = ChartPlan(
        chart_type="kpi",
        title="Total Revenue",
        field_mapping=FieldMapping(y=["total_revenue"]),
        summary="42500",
    )
    built = build_chart(plan, kpi_result)
    diff = DeepDiff(built.echarts_option, _golden("kpi_total_revenue.json"), ignore_order=True)
    assert not diff, f"Golden mismatch: {diff}"


# ── Structural / unit tests ───────────────────────────────────────────────────


def test_build_bar_structure(bar_result) -> None:
    plan = ChartPlan(
        chart_type="bar",
        title="Revenue by Region",
        field_mapping=FieldMapping(x="region", y=["revenue"]),
        summary=".",
    )
    built = build_chart(plan, bar_result)
    assert built.chart_type == "bar"
    assert built.title == "Revenue by Region"
    opt = built.echarts_option
    assert opt["series"][0]["type"] == "bar"
    assert opt["xAxis"]["data"] == ["North", "South", "East"]
    assert opt["series"][0]["data"] == [1200, 950, 1500]
    assert "_bar_max_labels" not in opt
    assert "_notes" not in opt


def test_build_table_returns_sentinel(wide_result) -> None:
    plan = ChartPlan(
        chart_type="table",
        title="Raw Data",
        field_mapping=FieldMapping(),
        summary="Table.",
    )
    built = build_chart(plan, wide_result)
    assert built.chart_type == "table"
    assert built.echarts_option["_aiChartType"] == "table"
    assert "columns" in built.echarts_option
    assert "rows" in built.echarts_option


def test_build_zero_rows_non_table_type(empty_result) -> None:
    plan = ChartPlan(
        chart_type="bar",
        title="Empty",
        field_mapping=FieldMapping(x="count", y=["count"]),
        summary=".",
    )
    built = build_chart(plan, empty_result)
    assert built.notes == ["No data returned."]
    assert built.echarts_option["title"]["subtext"] == "No data returned"


def test_build_pie_structure(pie_result) -> None:
    plan = ChartPlan(
        chart_type="pie",
        title="Category Distribution",
        field_mapping=FieldMapping(category="category", value="amount"),
        summary=".",
    )
    built = build_chart(plan, pie_result)
    assert built.chart_type == "pie"
    series = built.echarts_option["series"][0]
    assert series["type"] == "pie"
    assert len(series["data"]) == 4
    # No notes since 4 ≤ 8 default max categories
    assert built.notes == []


def test_build_pie_emits_note_when_over_max_categories(pie_result) -> None:
    plan = ChartPlan(
        chart_type="pie",
        title="Pie",
        field_mapping=FieldMapping(category="category", value="amount"),
        summary=".",
    )
    # max_categories=2 forces "Other" grouping
    built = build_chart(plan, pie_result, pie_max_categories=2)
    assert any("Other" in n for n in built.notes)
    assert len(built.echarts_option["series"][0]["data"]) == 2


def test_build_kpi_fallback_on_multiple_rows(bar_result) -> None:
    plan = ChartPlan(
        chart_type="kpi",
        title="KPI",
        field_mapping=FieldMapping(y=["revenue"]),
        summary=".",
    )
    built = build_chart(plan, bar_result)
    # chart_type stays "kpi" (the planned type); widget detects _aiChartType to pick table renderer
    assert built.echarts_option.get("_aiChartType") == "table"
    assert any("KPI chart requires exactly 1 row" in n for n in built.notes)


def test_build_line_structure(line_result) -> None:
    plan = ChartPlan(
        chart_type="line",
        title="Orders Over Time",
        field_mapping=FieldMapping(x="order_date", y=["count"]),
        summary=".",
    )
    built = build_chart(plan, line_result)
    assert built.chart_type == "line"
    assert "series" in built.echarts_option
    assert built.echarts_option["series"][0]["type"] == "line"


def test_build_stacked_bar_structure() -> None:
    from tests.chart.conftest import make_result

    result = make_result(
        [("region", "string"), ("sales_a", "number"), ("sales_b", "number")],
        [
            {"region": "North", "sales_a": 100, "sales_b": 200},
            {"region": "South", "sales_a": 80, "sales_b": 150},
        ],
    )
    plan = ChartPlan(
        chart_type="stacked_bar",
        title="Sales Breakdown",
        field_mapping=FieldMapping(x="region", y=["sales_a", "sales_b"]),
        summary=".",
    )
    built = build_chart(plan, result)
    assert built.chart_type == "stacked_bar"
    assert len(built.echarts_option["series"]) == 2
    for s in built.echarts_option["series"]:
        assert s["stack"] == "total"


def test_built_chart_has_no_internal_keys(bar_result) -> None:
    plan = ChartPlan(
        chart_type="bar",
        title="Test",
        field_mapping=FieldMapping(x="region", y=["revenue"]),
        summary=".",
    )
    built = build_chart(plan, bar_result)
    for key in built.echarts_option:
        assert not key.startswith("_"), f"Internal key leaked: {key!r}"
