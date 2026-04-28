from __future__ import annotations

from typing import Any

from app.chart.schemas import ChartPlan
from app.sql.schemas import ExecutionResult


def _col_type(result: ExecutionResult, col: str) -> str:
    for c in result.columns:
        if c.name == col:
            return c.type
    return "string"


def build_area(plan: ChartPlan, result: ExecutionResult, *, base: dict[str, Any]) -> dict[str, Any]:
    fm = plan.field_mapping
    rows = result.rows
    x_col = fm.x
    y_cols = fm.y

    x_type = _col_type(result, x_col) if x_col else "string"
    echarts_x_type = "time" if x_type in ("datetime", "date") else "category"
    x_data = [str(row.get(x_col, "")) for row in rows]

    show_symbols = len(rows) < 50
    series = [
        {
            "type": "line",
            "name": y_col,
            "data": (
                [[x_data[i], row.get(y_col)] for i, row in enumerate(rows)]
                if echarts_x_type == "time"
                else [row.get(y_col) for row in rows]
            ),
            "areaStyle": {},
            "stack": "total",
            "smooth": False,
            "showSymbol": show_symbols,
        }
        for y_col in y_cols
    ]

    x_axis: dict[str, Any] = {"type": echarts_x_type}
    if echarts_x_type == "category":
        x_axis["data"] = x_data

    option = dict(base)
    option.update(
        {
            "title": {"text": plan.title},
            "tooltip": {"trigger": "axis"},
            "legend": {"show": len(y_cols) > 1, "bottom": 0},
            "xAxis": x_axis,
            "yAxis": {"type": "value"},
            "series": series,
        }
    )
    return option
