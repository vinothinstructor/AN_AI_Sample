from __future__ import annotations

from typing import Any

from app.chart.schemas import ChartPlan
from app.sql.schemas import ExecutionResult


def build_table(plan: ChartPlan, result: ExecutionResult, *, base: dict[str, Any]) -> dict[str, Any]:
    """
    Returns a non-ECharts sentinel object that the widget renders as an HTML table.

    The widget detects `_aiChartType: "table"` and routes to its table renderer
    instead of passing this to ECharts.
    """
    return {
        "_aiChartType": "table",
        "columns": [{"name": c.name, "type": c.type} for c in result.columns],
        "rows": result.rows,
    }
