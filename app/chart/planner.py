from __future__ import annotations

import json
import re
import time
from pathlib import Path

import structlog
from openai import AsyncAzureOpenAI, RateLimitError
from openai import APIError as OpenAIAPIError
from pydantic import ValidationError
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.chart.errors import (
    ChartPlanInvalidMappingError,
    ChartPlannerContentFilterError,
    ChartPlannerFailedError,
)
from app.chart.schemas import ChartPlan, ChartType, PlannedChart
from app.observability.metrics import CHART_SUMMARY_GROUNDING_VIOLATIONS
from app.sql.schemas import ExecutionResult

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

_PROMPTS_DIR = Path(__file__).parent.parent / "llm" / "prompts"
_SYSTEM_TEMPLATE: str = (_PROMPTS_DIR / "system_chart_planner.txt").read_text()
_USER_TEMPLATE: str = (_PROMPTS_DIR / "user_chart_planner_template.txt").read_text()

_CORRECTION_MESSAGE = (
    "Your previous response was invalid. "
    "Return only valid JSON matching the ChartPlan schema. "
    "No prose, no markdown, no code fences."
)

_NUMBER_RE = re.compile(r"\b\d{3,}(?:[.,]\d+)?\b")


# ── Low-level API call (with tenacity retry for rate-limit / 5xx) ─────────────


@retry(
    retry=retry_if_exception_type((RateLimitError, OpenAIAPIError)),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(3),
    reraise=True,
)
async def _call_api(
    client: AsyncAzureOpenAI,
    messages: list[dict[str, str]],
    *,
    model_deployment: str,
    temperature: float,
    max_tokens: int,
    timeout_s: int,
) -> tuple[str, str, str, int, int]:
    """Returns (content, model, finish_reason, tokens_in, tokens_out)."""
    response = await client.chat.completions.create(
        model=model_deployment,
        messages=messages,  # type: ignore[arg-type]
        response_format={"type": "json_object"},
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=float(timeout_s),
    )
    choice = response.choices[0]
    content = choice.message.content or ""
    model = response.model or model_deployment
    finish_reason = choice.finish_reason or "stop"
    tokens_in = response.usage.prompt_tokens if response.usage else 0
    tokens_out = response.usage.completion_tokens if response.usage else 0
    return content, model, finish_reason, tokens_in, tokens_out


# ── Prompt building ───────────────────────────────────────────────────────────


def _schema_table(result: ExecutionResult) -> str:
    lines: list[str] = []
    for col in result.columns:
        # Gather up to 3 example values
        examples = []
        for row in result.rows[:5]:
            v = row.get(col.name)
            if v is not None and str(v) not in examples:
                examples.append(str(v))
            if len(examples) >= 3:
                break
        ex_str = ", ".join(examples[:3]) if examples else "—"
        lines.append(f"| {col.name} | {col.type} | {ex_str} |")
    return "\n".join(lines)


def _sample_rows_markdown(result: ExecutionResult, max_rows: int = 10) -> str:
    rows = result.rows
    if len(rows) <= max_rows:
        sample = rows
    else:
        half = max_rows // 2
        sample = rows[:half] + rows[-half:]

    if not sample:
        return "(no rows)"

    cols = [c.name for c in result.columns]
    header = "| " + " | ".join(cols) + " |"
    sep = "| " + " | ".join("---" for _ in cols) + " |"
    body = "\n".join(
        "| " + " | ".join(str(row.get(c, "")) for c in cols) + " |"
        for row in sample
    )
    return f"{header}\n{sep}\n{body}"


def _build_messages(
    user_prompt: str,
    result: ExecutionResult,
    *,
    user_chart_override: ChartType | None,
    assumptions_from_sql_stage: list[str] | None,
    now_iso: str,
    sample_rows: int = 10,
) -> list[dict[str, str]]:
    total = result.row_count
    sample_count = min(total, sample_rows)
    truncated_note = ", truncated" if result.truncated else ""

    override_instruction = ""
    if user_chart_override:
        override_instruction = (
            f"The user explicitly requested a **{user_chart_override}** chart. "
            "Use that chart type unless it is fundamentally incompatible with the data shape. "
            "If incompatible, explain why in the assumptions.\n\n"
        )

    sql_assumptions_section = ""
    if assumptions_from_sql_stage:
        bullets = "\n".join(f"- {a}" for a in assumptions_from_sql_stage)
        sql_assumptions_section = (
            f"## Assumptions already made by earlier pipeline stages\n\n{bullets}\n\n"
        )

    user_content = _USER_TEMPLATE.format(
        user_question=user_prompt,
        schema_table=_schema_table(result),
        sample_row_count=sample_count,
        total_row_count=total,
        truncated_note=truncated_note,
        sample_rows_markdown=_sample_rows_markdown(result, max_rows=sample_rows),
        override_instruction=override_instruction,
        sql_assumptions_section=sql_assumptions_section,
    )
    return [
        {"role": "system", "content": _SYSTEM_TEMPLATE.format(now_iso=now_iso)},
        {"role": "user", "content": user_content},
    ]


# ── Response parsing and safety checks ────────────────────────────────────────


def _parse_chart_plan(raw: str) -> ChartPlan:
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON: {exc}") from exc
    try:
        return ChartPlan.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Schema validation failed: {exc}") from exc


def _validate_column_refs(plan: ChartPlan, result: ExecutionResult) -> None:
    """Raise ChartPlanInvalidMappingError if any mapped column doesn't exist."""
    col_names = {c.name for c in result.columns}
    fm = plan.field_mapping
    candidates = (
        ([fm.x] if fm.x else [])
        + fm.y
        + ([fm.series_by] if fm.series_by else [])
        + ([fm.label] if fm.label else [])
        + ([fm.value] if fm.value else [])
        + ([fm.category] if fm.category else [])
        + ([fm.color_by] if fm.color_by else [])
    )
    unknown = [c for c in candidates if c not in col_names]
    if unknown:
        raise ChartPlanInvalidMappingError(unknown)


def _truncate_text(text: str, max_len: int, field: str) -> str:
    if len(text) <= max_len:
        return text
    logger.warning("chart.plan_field_truncated", field=field, original_len=len(text))
    return text[:max_len]


def _grounding_check(summary: str, result: ExecutionResult) -> str:
    """
    Best-effort: strip numeric tokens from the summary that don't appear in the data.
    This is NOT a proof of correctness — just a cheap hallucination sniff.
    """
    if not result.rows:
        return summary

    # Build a set of all numeric strings visible in the data
    data_numbers: set[str] = set()
    for row in result.rows:
        for v in row.values():
            s = str(v).replace(",", "")
            if re.match(r"^-?\d+(\.\d+)?$", s):
                data_numbers.add(s)
    # Also include row_count itself
    data_numbers.add(str(result.row_count))

    def _check_match(m: re.Match[str]) -> str:
        token = m.group(0).replace(",", "")
        if token in data_numbers:
            return m.group(0)
        # Large number not in data — strip it
        logger.info("chart.summary_number_stripped", number=token)
        CHART_SUMMARY_GROUNDING_VIOLATIONS.inc()
        return "several"

    return _NUMBER_RE.sub(_check_match, summary)


# ── Public API ────────────────────────────────────────────────────────────────


async def plan_chart(
    *,
    client: AsyncAzureOpenAI,
    user_prompt: str,
    execution_result: ExecutionResult,
    user_chart_override: ChartType | None = None,
    model_deployment: str,
    temperature: float = 0.2,
    max_tokens: int = 400,
    timeout_s: int = 15,
    assumptions_from_sql_stage: list[str] | None = None,
    now_iso: str | None = None,
    sample_rows: int = 10,
) -> PlannedChart:
    """
    Call the LLM to produce a ChartPlan.

    Raises:
        ChartPlannerFailedError — malformed response after 2 attempts
        ChartPlanInvalidMappingError — plan references columns that don't exist
        ChartPlannerContentFilterError — content filter triggered
    """
    from datetime import UTC, datetime

    if now_iso is None:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")

    messages = _build_messages(
        user_prompt,
        execution_result,
        user_chart_override=user_chart_override,
        assumptions_from_sql_stage=assumptions_from_sql_stage,
        now_iso=now_iso,
        sample_rows=sample_rows,
    )

    start = time.perf_counter()
    try:
        content, model, finish_reason, tok_in, tok_out = await _call_api(
            client,
            messages,
            model_deployment=model_deployment,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout_s=timeout_s,
        )
    except RateLimitError as exc:
        raise ChartPlannerFailedError(f"Rate limited: {exc}") from exc

    latency_ms = int((time.perf_counter() - start) * 1000)

    if finish_reason == "content_filter":
        raise ChartPlannerContentFilterError()

    # ── First parse attempt ────────────────────────────────────────────────────
    try:
        plan = _parse_chart_plan(content)
    except ValueError:
        # One retry with correction
        logger.warning("chart.planner_response_malformed", attempt=1)
        retry_msgs = list(messages) + [
            {"role": "assistant", "content": content},
            {"role": "user", "content": _CORRECTION_MESSAGE},
        ]
        start2 = time.perf_counter()
        try:
            content2, model2, finish_reason2, tok_in2, tok_out2 = await _call_api(
                client,
                retry_msgs,
                model_deployment=model_deployment,
                temperature=temperature,
                max_tokens=max_tokens,
                timeout_s=timeout_s,
            )
        except RateLimitError as exc:
            raise ChartPlannerFailedError(f"Rate limited on retry: {exc}") from exc
        latency_ms += int((time.perf_counter() - start2) * 1000)
        tok_in += tok_in2
        tok_out += tok_out2
        model = model2
        finish_reason = finish_reason2

        if finish_reason == "content_filter":
            raise ChartPlannerContentFilterError()

        try:
            plan = _parse_chart_plan(content2)
        except ValueError as exc:
            logger.warning("chart.planner_response_malformed", attempt=2)
            raise ChartPlannerFailedError(f"Invalid plan after 2 attempts: {exc}") from exc

    # ── Safety checks ──────────────────────────────────────────────────────────
    _validate_column_refs(plan, execution_result)

    # Enforce user override if LLM ignored it
    if user_chart_override is not None and plan.chart_type != user_chart_override:
        logger.info(
            "chart.override_enforced",
            requested=user_chart_override,
            llm_returned=plan.chart_type,
        )
        # Replace chart_type; keep the rest of the plan
        plan = plan.model_copy(update={"chart_type": user_chart_override})

    # Truncate fields if needed
    plan = plan.model_copy(
        update={
            "title": _truncate_text(plan.title, 120, "title"),
            "summary": _grounding_check(
                _truncate_text(plan.summary, 500, "summary"),
                execution_result,
            ),
        }
    )

    return PlannedChart(
        plan=plan,
        model_used=model,
        tokens_in=tok_in,
        tokens_out=tok_out,
        latency_ms=latency_ms,
        finish_reason=finish_reason,
    )
