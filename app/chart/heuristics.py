from __future__ import annotations

import re

import structlog

from app.chart.schemas import ChartPlan, ChartType, FieldMapping
from app.sql.schemas import ExecutionResult

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

_SHARE_WORDS = re.compile(
    r"\b(?:share|breakdown|proportion|percentage|percent|distribution|composition)\b",
    re.IGNORECASE,
)


def _col_type(result: ExecutionResult, col: str) -> str:
    for c in result.columns:
        if c.name == col:
            return c.type
    return "other"


def heuristic_chart_plan(
    result: ExecutionResult,
    user_prompt: str,
    *,
    user_chart_override: ChartType | None = None,
) -> ChartPlan:
    """
    Pick a chart type and field mapping from the result shape alone — no LLM.

    Rules are applied in order; first match wins.
    Used as a fallback when the LLM planner fails.
    """
    cols = result.columns
    rows = result.rows
    n_rows = result.row_count
    col_names = [c.name for c in cols]

    # Categorise columns by type
    datetime_cols = [c.name for c in cols if c.type in ("datetime", "date")]
    numeric_cols = [c.name for c in cols if c.type in ("number", "integer")]
    string_cols = [c.name for c in cols if c.type == "string"]

    title = "Results"
    summary = f"Showing {n_rows} row{'s' if n_rows != 1 else ''} with columns: {', '.join(col_names)}."
    assumptions: list[str] = []

    def _make(chart_type: ChartType, fm: FieldMapping) -> ChartPlan:
        logger.info(
            "chart.heuristic_used",
            chart_type=chart_type,
            n_rows=n_rows,
            n_cols=len(cols),
        )
        return ChartPlan(
            chart_type=chart_type,
            title=title,
            field_mapping=fm,
            summary=summary,
            assumptions=assumptions,
            confidence="low",
        )

    # Rule 0: User explicitly requested a chart type
    if user_chart_override is not None:
        fm = _derive_mapping(user_chart_override, datetime_cols, numeric_cols, string_cols)
        return _make(user_chart_override, fm)

    # Rule 1: 0 rows → table
    if n_rows == 0:
        return _make("table", FieldMapping())

    # Rule 2: 1 row × 1 numeric column → kpi
    if n_rows == 1 and len(cols) == 1 and numeric_cols:
        return _make("kpi", FieldMapping(y=[numeric_cols[0]]))

    # Rule 3: 1 row × multiple columns → table
    if n_rows == 1:
        return _make("table", FieldMapping())

    # Rule 4: datetime/date column + ≥1 numeric → line
    if datetime_cols and numeric_cols:
        return _make(
            "line",
            FieldMapping(x=datetime_cols[0], y=numeric_cols[:2]),
        )

    # Rule 5: exactly 1 string + exactly 1 numeric + few rows
    if len(string_cols) == 1 and len(numeric_cols) == 1:
        if n_rows <= 12:
            if _SHARE_WORDS.search(user_prompt):
                return _make(
                    "pie",
                    FieldMapping(category=string_cols[0], value=numeric_cols[0]),
                )
            return _make(
                "bar",
                FieldMapping(x=string_cols[0], y=numeric_cols),
            )

    # Rule 6: 2+ string + 1 numeric → stacked_bar
    if len(string_cols) >= 2 and len(numeric_cols) == 1:
        return _make(
            "stacked_bar",
            FieldMapping(x=string_cols[0], y=numeric_cols, series_by=string_cols[1]),
        )

    # Rule 7: wide result (5+ cols) or >50 rows without clear dimension → table
    if len(cols) >= 5 or n_rows > 50:
        return _make("table", FieldMapping())

    # Rule 8: default → table
    return _make("table", FieldMapping())


def _derive_mapping(
    chart_type: ChartType,
    datetime_cols: list[str],
    numeric_cols: list[str],
    string_cols: list[str],
) -> FieldMapping:
    """Best-effort field mapping when a chart type is known but came from user override."""
    dim_cols = datetime_cols or string_cols

    if chart_type in ("bar", "line", "area"):
        x = dim_cols[0] if dim_cols else (numeric_cols[0] if numeric_cols else None)
        y = numeric_cols[:2] if numeric_cols else []
        return FieldMapping(x=x, y=y)

    if chart_type == "stacked_bar":
        x = dim_cols[0] if dim_cols else None
        y = numeric_cols[:1] if numeric_cols else []
        series_by = dim_cols[1] if len(dim_cols) > 1 else None
        return FieldMapping(x=x, y=y, series_by=series_by)

    if chart_type == "pie":
        cat = (string_cols or dim_cols)[0] if (string_cols or dim_cols) else None
        val = numeric_cols[0] if numeric_cols else None
        return FieldMapping(category=cat, value=val)

    if chart_type == "kpi":
        y = numeric_cols[:1] if numeric_cols else []
        return FieldMapping(y=y)

    if chart_type == "scatter":
        x = numeric_cols[0] if numeric_cols else None
        y = [numeric_cols[1]] if len(numeric_cols) > 1 else (numeric_cols[:1] if numeric_cols else [])
        return FieldMapping(x=x, y=y)

    return FieldMapping()  # table
