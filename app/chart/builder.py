from __future__ import annotations

import json
from typing import Any, Literal

import structlog

from app.chart.schemas import BuiltChart, ChartPlan, ChartType, FieldMapping
from app.sql.schemas import ExecutionResult

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

_PALETTE = [
    "#5470c6", "#91cc75", "#fac858", "#ee6666",
    "#73c0de", "#3ba272", "#fc8452", "#9a60b4",
]

_OPTION_SIZE_LIMIT = 1_000_000  # bytes


def _base_options(*, bar_max_labels: int = 20) -> dict[str, Any]:
    return {
        "color": _PALETTE,
        "textStyle": {"fontFamily": "var(--ai-chart-font)"},
        "animation": False,
        "grid": {"containLabel": True, "left": "3%", "right": "4%", "bottom": "3%", "top": "10%"},
        "_bar_max_labels": bar_max_labels,  # passed to bar template, stripped before return
    }


def build_chart(
    plan: ChartPlan,
    result: ExecutionResult,
    *,
    theme: Literal["light", "dark", "auto"] = "auto",
    bar_max_labels: int = 20,
    pie_max_categories: int = 8,
) -> BuiltChart:
    """
    Deterministic ECharts option builder.

    Dispatches to the appropriate template function, applies shared base options,
    checks the 1 MB size cap, and returns a BuiltChart.
    Never raises on empty data — returns a valid (possibly empty) chart.
    """
    from app.chart.templates.area import build_area
    from app.chart.templates.bar import build_bar
    from app.chart.templates.kpi import build_kpi
    from app.chart.templates.line import build_line
    from app.chart.templates.pie import build_pie
    from app.chart.templates.scatter import build_scatter
    from app.chart.templates.stacked_bar import build_stacked_bar
    from app.chart.templates.table import build_table

    base = _base_options(bar_max_labels=bar_max_labels)
    notes: list[str] = []

    ct = plan.chart_type

    if result.row_count == 0 and ct not in ("kpi", "table"):
        echarts_option: dict[str, Any] = {
            **base,
            "title": {"text": plan.title, "subtext": "No data returned"},
        }
        echarts_option.pop("_bar_max_labels", None)
        return BuiltChart(
            chart_type=ct,
            title=plan.title,
            summary=plan.summary,
            assumptions=plan.assumptions,
            echarts_option=echarts_option,
            notes=["No data returned."],
        )

    _dispatch = {
        "bar": lambda p, r: build_bar(p, r, base=base),
        "stacked_bar": lambda p, r: build_stacked_bar(p, r, base=base),
        "line": lambda p, r: build_line(p, r, base=base),
        "area": lambda p, r: build_area(p, r, base=base),
        "pie": lambda p, r: build_pie(p, r, base=base, max_categories=pie_max_categories),
        "kpi": lambda p, r: build_kpi(p, r, base=base),
        "table": lambda p, r: build_table(p, r, base=base),
        "scatter": lambda p, r: build_scatter(p, r, base=base),
    }

    raw = _dispatch[ct](plan, result)

    # Extract any notes emitted by the template
    if "_notes" in raw:
        notes.extend(n for n in raw.pop("_notes") if n)

    # Remove internal keys before returning
    raw.pop("_bar_max_labels", None)

    # Size cap check
    try:
        option_json = json.dumps(raw, default=str)
    except (TypeError, ValueError) as exc:
        logger.warning("chart.option_serialization_failed", error=str(exc))
        option_json = "{}"
        raw = {}

    if len(option_json) > _OPTION_SIZE_LIMIT:
        size_kb = len(option_json) // 1024
        logger.warning("chart.option_too_large", size_kb=size_kb)
        notes.append(f"Chart option exceeded 1 MB ({size_kb} KB); showing table instead.")
        table_plan = ChartPlan(
            chart_type="table",
            title=plan.title,
            field_mapping=FieldMapping(),
            summary=plan.summary,
        )
        raw = build_table(table_plan, result, base={})
        ct = "table"

    return BuiltChart(
        chart_type=ct,
        title=plan.title,
        summary=plan.summary,
        assumptions=plan.assumptions,
        echarts_option=raw,
        notes=notes,
    )
