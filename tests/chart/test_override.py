"""Tests for detect_user_chart_override."""
from __future__ import annotations

import pytest

from app.chart.override import detect_user_chart_override


@pytest.mark.parametrize(
    "prompt,expected",
    [
        # Explicit chart type mentions
        ("show as a bar chart", "bar"),
        ("display as bar graph", "bar"),
        ("use a stacked bar chart", "stacked_bar"),
        ("stacked bar graph please", "stacked_bar"),
        ("give me a pie chart", "pie"),
        ("pie graph of revenue", "pie"),
        ("show as a line chart", "line"),
        ("line graph over time", "line"),
        ("area chart of revenue over time", "area"),
        ("I want a KPI", "kpi"),
        ("as a kpi", "kpi"),
        ("single number please", "kpi"),
        ("scatter plot of price vs quantity", "scatter"),
        ("show in table form", "table"),
        ("show as a table", "table"),
        ("show as raw data", "table"),
        # No chart type — should return None
        ("revenue by region", None),
        ("total orders this month", None),
        ("top 10 customers", None),
        # False-positive guards
        ("barbell exercises", None),        # "bar" only from "barbell" — should not match
        ("scatter-brained analysis", None), # "scatter" without "plot" — should not match
        # Most-specific wins: "stacked bar" beats bare "bar chart"
        ("stacked bar beats bar chart", "stacked_bar"),
    ],
)
def test_detect_override(prompt: str, expected: str | None) -> None:
    assert detect_user_chart_override(prompt) == expected
