from __future__ import annotations

from typing import Any

from app.chart.formatting import format_number
from app.chart.schemas import ChartPlan
from app.sql.schemas import ExecutionResult


def build_bar(plan: ChartPlan, result: ExecutionResult, *, base: dict[str, Any]) -> dict[str, Any]:
    fm = plan.field_mapping
    rows = result.rows
    x_col = fm.x
    y_cols = fm.y

    categories = [str(row.get(x_col, "")) for row in rows]

    multi_series = len(y_cols) > 1
    show_labels = len(categories) <= base.get("_bar_max_labels", 20)

    series = []
    for y_col in y_cols:
        data = [row.get(y_col) for row in rows]
        s: dict[str, Any] = {
            "type": "bar",
            "name": y_col,
            "data": data,
        }
        if show_labels:
            s["label"] = {"show": True, "position": "top"}
        series.append(s)

    option = dict(base)
    option.pop("_bar_max_labels", None)
    option.update(
        {
            "title": {"text": plan.title},
            "tooltip": {"trigger": "axis"},
            "legend": {"show": multi_series, "bottom": 0},
            "xAxis": {"type": "category", "data": categories},
            "yAxis": {"type": "value"},
            "series": series,
        }
    )
    return option
