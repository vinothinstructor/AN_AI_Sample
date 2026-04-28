from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator

ChartType = Literal[
    "bar",          # categorical x, one or more numeric y series, vertical bars
    "stacked_bar",  # like bar but series stack
    "line",         # ordered/temporal x, one or more numeric y series
    "area",         # stacked line with filled area — cumulative time series
    "pie",          # single categorical dimension + single numeric measure
    "kpi",          # single scalar value
    "table",        # raw tabular display when no chart makes sense
    "scatter",      # two numeric dimensions, optional categorical color
]


class FieldMapping(BaseModel):
    x: str | None = None
    y: list[str] = []
    series_by: str | None = None
    label: str | None = None
    value: str | None = None
    category: str | None = None
    color_by: str | None = None


class ChartPlan(BaseModel):
    chart_type: ChartType
    title: str = Field(max_length=120)
    field_mapping: FieldMapping
    summary: str = Field(max_length=500)
    assumptions: list[str] = []
    confidence: Literal["high", "medium", "low"] = "high"

    @model_validator(mode="after")
    def _validate_mapping_for_type(self) -> ChartPlan:
        ct = self.chart_type
        fm = self.field_mapping

        if ct in ("bar", "stacked_bar", "line", "area"):
            if fm.x is None:
                raise ValueError(f"{ct} chart requires field_mapping.x")
            if not fm.y:
                raise ValueError(f"{ct} chart requires at least one field_mapping.y entry")

        elif ct == "pie":
            if fm.category is None:
                raise ValueError("pie chart requires field_mapping.category")
            if fm.value is None:
                raise ValueError("pie chart requires field_mapping.value")

        elif ct == "kpi":
            if not fm.y and fm.label is None:
                raise ValueError("kpi chart requires field_mapping.y or field_mapping.label")
            if fm.y and len(fm.y) > 1:
                raise ValueError("kpi chart supports at most one field_mapping.y entry")

        elif ct == "scatter":
            if fm.x is None:
                raise ValueError("scatter chart requires field_mapping.x")
            if not fm.y:
                raise ValueError("scatter chart requires at least one field_mapping.y entry")

        # table: no requirements
        return self


class BuiltChart(BaseModel):
    chart_type: ChartType
    title: str
    summary: str
    assumptions: list[str]
    echarts_option: dict[str, Any]
    notes: list[str] = []


class PlannedChart(BaseModel):
    """Output of the chart planner — ChartPlan plus LLM telemetry."""

    plan: ChartPlan
    model_used: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    finish_reason: str
