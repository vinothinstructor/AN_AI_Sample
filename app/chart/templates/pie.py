from __future__ import annotations

from typing import Any

from app.chart.formatting import group_small_categories
from app.chart.schemas import ChartPlan
from app.sql.schemas import ExecutionResult


def build_pie(
    plan: ChartPlan,
    result: ExecutionResult,
    *,
    base: dict[str, Any],
    max_categories: int = 8,
) -> dict[str, Any]:
    fm = plan.field_mapping
    rows = result.rows
    cat_col = fm.category
    val_col = fm.value

    notes: list[str] = []
    if len(rows) > max_categories:
        rows = group_small_categories(rows, cat_col, val_col, max_categories=max_categories)
        notes.append(f"Smallest categories grouped into 'Other' (>{max_categories} categories).")

    data = [{"name": str(row.get(cat_col, "")), "value": row.get(val_col)} for row in rows]

    option = dict(base)
    option.update(
        {
            "title": {"text": plan.title},
            "tooltip": {"trigger": "item"},
            "legend": {"orient": "vertical", "left": "left"},
            "series": [
                {
                    "type": "pie",
                    "radius": ["30%", "70%"],
                    "data": data,
                    "label": {"formatter": "{b}: {d}%"},
                    "emphasis": {"itemStyle": {"shadowBlur": 10}},
                }
            ],
            "_notes": notes,
        }
    )
    return option
