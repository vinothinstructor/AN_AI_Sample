from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel

from app.chart.schemas import BuiltChart
from app.sql.schemas import ExecutionResult


class TokenUsage(BaseModel):
    prompt: int
    completion: int
    total: int


class PipelineTimings(BaseModel):
    retrieval_ms: int
    prompt_build_ms: int | None = None
    llm_ms: int | None = None
    validation_ms: int | None = None
    execution_ms: int | None = None
    llm_chart_ms: int | None = None
    chart_build_ms: int | None = None
    total_ms: int


class AskPipelineResult(BaseModel):
    outcome: Literal["data", "clarification", "out_of_scope", "error"]
    data: ExecutionResult | None = None
    sql: str | None = None
    assumptions: list[str] = []
    clarification_question: str | None = None
    error_code: str | None = None
    error_message_user_facing: str | None = None
    timings: PipelineTimings
    model_used: str | None = None
    model_used_chart: str | None = None
    tokens: TokenUsage | None = None
    chart: BuiltChart | None = None


# For use in the AskResponse (no circular import with models/api.py)
AskPipelineResultDict = dict[str, Any]
