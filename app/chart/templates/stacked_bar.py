from __future__ import annotations

from typing import Any

from app.chart.schemas import ChartPlan
from app.sql.schemas import ExecutionResult


def build_stacked_bar(plan: ChartPlan, result: ExecutionResult, *, base: dict[str, Any]) -> dict[str, Any]:
    fm = plan.field_mapping
    rows = result.rows
    x_col = fm.x
    y_cols = fm.y

    categories = [str(row.get(x_col, "")) for row in rows]
    rotate = 45 if len(categories) > 10 else 0

    series = [
        {
            "type": "bar",
            "name": y_col,
            "stack": "total",
            "data": [row.get(y_col) for row in rows],
        }
        for y_col in y_cols
    ]

    option = dict(base)
    option.update(
        {
            "title": {"text": plan.title},
            "tooltip": {"trigger": "axis"},
            "legend": {"show": True, "bottom": 0},
            "xAxis": {
                "type": "category",
                "data": categories,
                "axisLabel": {"rotate": rotate},
            },
            "yAxis": {"type": "value"},
            "series": series,
        }
    )
    return option
