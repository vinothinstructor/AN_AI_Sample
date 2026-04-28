from __future__ import annotations

from typing import Any

from app.chart.schemas import ChartPlan
from app.sql.schemas import ExecutionResult


def build_scatter(plan: ChartPlan, result: ExecutionResult, *, base: dict[str, Any]) -> dict[str, Any]:
    fm = plan.field_mapping
    rows = result.rows
    x_col = fm.x
    y_col = fm.y[0] if fm.y else None
    color_by = fm.color_by
    notes: list[str] = []

    if fm.y and len(fm.y) > 1:
        notes.append(f"Only the first y-column ({fm.y[0]!r}) is used; additional y-columns ignored.")

    if color_by:
        # Split into series per color_by value
        groups: dict[str, list[list[Any]]] = {}
        for row in rows:
            group_key = str(row.get(color_by, ""))
            point = [row.get(x_col), row.get(y_col)]
            groups.setdefault(group_key, []).append(point)
        series = [
            {"type": "scatter", "name": gk, "data": gdata}
            for gk, gdata in sorted(groups.items())
        ]
        show_legend = True
    else:
        data = [[row.get(x_col), row.get(y_col)] for row in rows]
        series = [{"type": "scatter", "name": y_col or "value", "data": data}]
        show_legend = False

    option = dict(base)
    option.update(
        {
            "title": {"text": plan.title},
            "tooltip": {"trigger": "item"},
            "legend": {"show": show_legend, "bottom": 0},
            "xAxis": {"type": "value", "name": x_col or ""},
            "yAxis": {"type": "value", "name": y_col or ""},
            "series": series,
            "_notes": notes,
        }
    )
    return option
