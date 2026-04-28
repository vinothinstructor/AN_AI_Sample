from __future__ import annotations

from typing import Any

from app.chart.formatting import pivot_rows_by
from app.chart.schemas import ChartPlan
from app.sql.schemas import ExecutionResult


def _col_type(result: ExecutionResult, col: str) -> str:
    for c in result.columns:
        if c.name == col:
            return c.type
    return "string"


def build_line(plan: ChartPlan, result: ExecutionResult, *, base: dict[str, Any]) -> dict[str, Any]:
    fm = plan.field_mapping
    rows = result.rows
    x_col = fm.x
    y_cols = fm.y
    series_by = fm.series_by

    x_type = _col_type(result, x_col) if x_col else "string"
    echarts_x_type = "time" if x_type in ("datetime", "date") else "category"

    show_symbols = len(rows) < 50

    if series_by and len(y_cols) == 1:
        # Pivot: each unique series_by value becomes a series
        pivot = pivot_rows_by(rows, series_by, y_cols[0], x_col)
        x_data = sorted({str(row.get(x_col, "")) for row in rows})
        series = [
            {
                "type": "line",
                "name": pv_name,
                "data": pv_values,
                "smooth": False,
                "showSymbol": show_symbols,
            }
            for pv_name, pv_values in pivot.items()
        ]
    else:
        x_data = [str(row.get(x_col, "")) for row in rows]
        series = [
            {
                "type": "line",
                "name": y_col,
                "data": [row.get(y_col) for row in rows],
                "smooth": False,
                "showSymbol": show_symbols,
            }
            for y_col in y_cols
        ]

    multi_series = len(series) > 1
    option = dict(base)
    option.update(
        {
            "title": {"text": plan.title},
            "tooltip": {"trigger": "axis"},
            "legend": {"show": multi_series, "bottom": 0},
            "xAxis": {"type": echarts_x_type, "data": x_data if echarts_x_type == "category" else None},
            "yAxis": {"type": "value"},
            "series": series,
        }
    )
    # Remove None data key for time axis
    if echarts_x_type == "time":
        option["xAxis"].pop("data", None)
        # For time axis, series data should be [timestamp, value] pairs
        if not (series_by and len(y_cols) == 1):
            for i, y_col in enumerate(y_cols):
                option["series"][i]["data"] = [
                    [str(row.get(x_col, "")), row.get(y_col)] for row in rows
                ]
    return option
