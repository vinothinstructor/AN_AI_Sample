from __future__ import annotations

from typing import Any

from app.chart.formatting import format_number
from app.chart.schemas import ChartPlan
from app.sql.schemas import ExecutionResult


def build_kpi(plan: ChartPlan, result: ExecutionResult, *, base: dict[str, Any]) -> dict[str, Any]:
    fm = plan.field_mapping
    rows = result.rows
    notes: list[str] = []

    # KPI requires exactly 1 row; fall back to table sentinel if not
    if len(rows) != 1:
        notes.append(
            f"KPI chart requires exactly 1 row; got {len(rows)}. Showing table instead."
        )
        return {
            "_aiChartType": "table",
            "columns": [{"name": c.name, "type": c.type} for c in result.columns],
            "rows": rows,
            "_notes": notes,
        }

    row = rows[0]
    col_name = (fm.y[0] if fm.y else None) or fm.label
    if col_name is None:
        # Pick the first numeric column
        for c in result.columns:
            if c.type in ("number", "integer"):
                col_name = c.name
                break
        if col_name is None:
            col_name = result.columns[0].name if result.columns else None

    raw_value = row.get(col_name) if col_name else None
    try:
        formatted = format_number(float(raw_value))  # type: ignore[arg-type]
    except (TypeError, ValueError):
        formatted = str(raw_value) if raw_value is not None else "—"

    option = dict(base)
    option.update(
        {
            "title": {
                "text": plan.title,
                "textStyle": {"fontSize": 16, "fontWeight": "normal"},
                "subtext": formatted,
                "subtextStyle": {"fontSize": 42, "fontWeight": "bold", "color": "#333"},
                "left": "center",
                "top": "center",
            },
            "_notes": notes,
        }
    )
    return option
