"""Tests for heuristic_chart_plan."""
from __future__ import annotations

import pytest

from app.chart.heuristics import heuristic_chart_plan
from tests.chart.conftest import make_result


def test_zero_rows_returns_table() -> None:
    result = make_result([("count", "integer")], [])
    plan = heuristic_chart_plan(result, "show count")
    assert plan.chart_type == "table"
    assert plan.confidence == "low"


def test_single_row_single_numeric_returns_kpi() -> None:
    result = make_result([("total", "integer")], [{"total": 42}])
    plan = heuristic_chart_plan(result, "total orders")
    assert plan.chart_type == "kpi"
    assert plan.field_mapping.y == ["total"]
    assert plan.confidence == "low"


def test_single_row_multiple_columns_returns_table() -> None:
    result = make_result(
        [("a", "integer"), ("b", "string")],
        [{"a": 1, "b": "x"}],
    )
    plan = heuristic_chart_plan(result, "summary")
    assert plan.chart_type == "table"


def test_date_numeric_returns_line() -> None:
    result = make_result(
        [("day", "date"), ("sales", "number")],
        [{"day": "2024-01-01", "sales": 100}, {"day": "2024-02-01", "sales": 150}],
    )
    plan = heuristic_chart_plan(result, "sales over time")
    assert plan.chart_type == "line"
    assert plan.field_mapping.x == "day"
    assert "sales" in plan.field_mapping.y


def test_datetime_numeric_returns_line() -> None:
    result = make_result(
        [("ts", "datetime"), ("count", "integer")],
        [{"ts": "2024-01-01T00:00:00", "count": 5}],
    )
    plan = heuristic_chart_plan(result, "count over time")
    assert plan.chart_type == "line"


def test_string_numeric_few_rows_returns_bar() -> None:
    result = make_result(
        [("region", "string"), ("revenue", "number")],
        [{"region": "A", "revenue": 100}, {"region": "B", "revenue": 200}],
    )
    plan = heuristic_chart_plan(result, "revenue by region")
    assert plan.chart_type == "bar"
    assert plan.field_mapping.x == "region"


def test_share_keyword_returns_pie() -> None:
    result = make_result(
        [("category", "string"), ("amount", "number")],
        [{"category": str(i), "amount": i * 10} for i in range(5)],
    )
    plan = heuristic_chart_plan(result, "show the breakdown by category")
    assert plan.chart_type == "pie"
    assert plan.field_mapping.category == "category"
    assert plan.field_mapping.value == "amount"


def test_two_strings_one_numeric_returns_stacked_bar() -> None:
    result = make_result(
        [("region", "string"), ("category", "string"), ("sales", "number")],
        [
            {"region": "North", "category": "A", "sales": 100},
            {"region": "South", "category": "B", "sales": 200},
        ],
    )
    plan = heuristic_chart_plan(result, "sales by region and category")
    assert plan.chart_type == "stacked_bar"
    assert plan.field_mapping.x == "region"
    assert plan.field_mapping.series_by == "category"


def test_wide_result_returns_table() -> None:
    result = make_result(
        [(f"col{i}", "string") for i in range(6)],
        [{f"col{i}": f"val{i}" for i in range(6)}],
    )
    plan = heuristic_chart_plan(result, "show data")
    assert plan.chart_type == "table"


def test_many_rows_string_numeric_returns_table() -> None:
    result = make_result(
        [("name", "string"), ("score", "number")],
        [{"name": f"item_{i}", "score": i} for i in range(60)],
    )
    plan = heuristic_chart_plan(result, "top items")
    assert plan.chart_type == "table"


def test_user_override_respected() -> None:
    result = make_result(
        [("region", "string"), ("revenue", "number")],
        [{"region": "A", "revenue": 100}],
    )
    plan = heuristic_chart_plan(result, "pie chart please", user_chart_override="pie")
    assert plan.chart_type == "pie"


def test_all_heuristic_plans_have_low_confidence() -> None:
    result = make_result([("x", "string"), ("y", "number")], [{"x": "A", "y": 1}])
    plan = heuristic_chart_plan(result, "show data")
    assert plan.confidence == "low"
