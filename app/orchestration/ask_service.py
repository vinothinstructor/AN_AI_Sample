from __future__ import annotations

import hashlib
import time
from collections.abc import Callable
from typing import Any

import structlog
from openai import AsyncAzureOpenAI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.auth.models import UserContext
from app.chart.builder import build_chart
from app.chart.errors import ChartPlannerContentFilterError
from app.chart.heuristics import heuristic_chart_plan
from app.chart.override import detect_user_chart_override
from app.chart.planner import plan_chart
from app.chart.schemas import BuiltChart
from app.config import Settings
from app.llm.chat import (
    LlmContentFilterError,
    LlmError,
    LlmMalformedResponseError,
    LlmRateLimitError,
    generate_sql,
)
from app.llm.prompt_builder import ChatMessages, build_sql_generation_prompt
from app.models.api import AskRequest
from app.observability.metrics import (
    ASK_PIPELINE_DURATION,
    ASK_PIPELINE_OUTCOMES,
    ASK_PIPELINE_STAGE_DURATION,
    CHART_BUILDER_DURATION,
    CHART_PLANNER_DURATION,
    CHART_PLANNER_FALLBACK,
    CHART_TYPES,
    LLM_CALLS,
    LLM_TOKENS,
    SQL_EXECUTION_ERRORS,
    SQL_VALIDATION_REJECTIONS,
)
from app.orchestration.schemas import AskPipelineResult, PipelineTimings, TokenUsage
from app.rag.embeddings import embed_text
from app.rag.repository import list_active_tables
from app.rag.retrieval import retrieve_context
from app.rag.schemas import RetrievalContext
from app.sql.errors import (
    SqlExecutionError,
    SqlTimeoutError,
    SqlValidationError,
    WarehouseConnectionError,
)
from app.sql.executor import execute_query
from app.sql.schemas import ExecutionResult, QualifiedTableName
from app.sql.validator import validate_sql

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)


def _prompt_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


class AskService:
    """
    Orchestration root for the /ask pipeline.

    Pipeline: embed query → retrieve context → build prompt → generate SQL →
              validate SQL → execute SQL → return structured result.

    Retry policy: on SQL validation failure, the LLM is retried exactly once
    with the validation error appended as a correction message.
    """

    def __init__(
        self,
        *,
        aoai_client: AsyncAzureOpenAI,
        metadata_session_factory: async_sessionmaker[AsyncSession],
        warehouse_session_factory: async_sessionmaker[AsyncSession],
        settings: Settings,
    ) -> None:
        self._client = aoai_client
        self._meta_factory = metadata_session_factory
        self._wh_factory = warehouse_session_factory
        self._settings = settings

    async def ask(
        self,
        user: UserContext,
        request: AskRequest,
        request_id: str,
    ) -> AskPipelineResult:
        ph = _prompt_hash(request.prompt)
        overall_start = time.perf_counter()
        s = self._settings

        logger.debug("ask.pipeline_start", request_id=request_id, prompt_hash=ph)

        # ── Step 1: Retrieve context ──────────────────────────────────────────
        ret_start = time.perf_counter()
        retrieval: RetrievalContext
        active_tables_map: dict[QualifiedTableName, bool]  # fqn → tenant_scoped

        try:
            async with self._meta_factory() as meta_session:
                query_embedding = await embed_text(self._client, request.prompt, s)
                retrieval = await retrieve_context(
                    meta_session, request.prompt, query_embedding, s
                )
                active_tables = await list_active_tables(meta_session)
                active_tables_map = {
                    QualifiedTableName(t.schema_name, t.table_name): t.tenant_scoped
                    for t in active_tables
                }
        except Exception as exc:
            retrieval_ms = int((time.perf_counter() - ret_start) * 1000)
            logger.warning("ask.retrieval_failed", prompt_hash=ph, error=str(exc))
            return self._error_result(
                "retrieval_failed",
                "Could not retrieve relevant context. Please try again.",
                PipelineTimings(retrieval_ms=retrieval_ms, total_ms=retrieval_ms),
            )

        retrieval_ms = int((time.perf_counter() - ret_start) * 1000)
        ASK_PIPELINE_STAGE_DURATION.labels(stage="retrieval").observe(retrieval_ms / 1000)

        # ── Step 2: Short-circuit if nothing was retrieved ────────────────────
        if not retrieval.tables and not retrieval.examples:
            total_ms = int((time.perf_counter() - overall_start) * 1000)
            logger.info(
                "ask.no_retrieval_context",
                prompt_hash=ph,
                retrieval_latency_ms=retrieval_ms,
            )
            return AskPipelineResult(
                outcome="clarification",
                clarification_question=(
                    "I couldn't find relevant schema context for your question. "
                    "Could you provide more details about which data you're looking for?"
                ),
                timings=PipelineTimings(retrieval_ms=retrieval_ms, total_ms=total_ms),
            )

        # ── Step 3: Build prompt ──────────────────────────────────────────────
        pb_start = time.perf_counter()
        messages, token_count = build_sql_generation_prompt(
            request.prompt,
            retrieval,
            tenant_id=user.tenant_id,
            warehouse_dialect=s.warehouse_dialect,
            token_budget=s.llm_prompt_token_budget,
        )
        prompt_build_ms = int((time.perf_counter() - pb_start) * 1000)
        ASK_PIPELINE_STAGE_DURATION.labels(stage="prompt_build").observe(prompt_build_ms / 1000)

        # ── Step 4 + 6: Generate SQL + Validate (with one retry) ─────────────
        allowed_tables = set(active_tables_map.keys())
        tenant_scoped_tables = {fqn for fqn, scoped in active_tables_map.items() if scoped}
        required_params: set[str] = {"tenant_id"}

        llm_result, validated_sql, llm_ms, val_ms = await self._generate_and_validate(
            messages=messages,
            ph=ph,
            allowed_tables=allowed_tables,
            tenant_scoped_tables=tenant_scoped_tables,
            required_params=required_params,
            retrieval=retrieval,
        )

        if llm_result is None:
            # Error already logged; return error result
            total_ms = int((time.perf_counter() - overall_start) * 1000)
            return self._error_result(
                "llm_failed",
                "The AI failed to generate a valid query. Please try rephrasing.",
                PipelineTimings(
                    retrieval_ms=retrieval_ms,
                    prompt_build_ms=prompt_build_ms,
                    llm_ms=llm_ms,
                    validation_ms=val_ms,
                    total_ms=total_ms,
                ),
            )

        gen = llm_result.sql_generation

        # Handle non-SQL outcomes
        if gen.needs_clarification:
            total_ms = int((time.perf_counter() - overall_start) * 1000)
            LLM_CALLS.labels(outcome="clarification").inc()
            return AskPipelineResult(
                outcome="clarification",
                clarification_question=gen.clarification_question,
                timings=PipelineTimings(
                    retrieval_ms=retrieval_ms,
                    prompt_build_ms=prompt_build_ms,
                    llm_ms=llm_ms,
                    total_ms=total_ms,
                ),
                model_used=llm_result.model,
                tokens=TokenUsage(
                    prompt=llm_result.tokens_in,
                    completion=llm_result.tokens_out,
                    total=llm_result.tokens_in + llm_result.tokens_out,
                ),
            )

        if gen.is_out_of_scope:
            total_ms = int((time.perf_counter() - overall_start) * 1000)
            LLM_CALLS.labels(outcome="out_of_scope").inc()
            return AskPipelineResult(
                outcome="out_of_scope",
                timings=PipelineTimings(
                    retrieval_ms=retrieval_ms,
                    prompt_build_ms=prompt_build_ms,
                    llm_ms=llm_ms,
                    total_ms=total_ms,
                ),
                model_used=llm_result.model,
            )

        if validated_sql is None:
            total_ms = int((time.perf_counter() - overall_start) * 1000)
            return self._error_result(
                "validation_failed",
                "The generated SQL could not be validated. Please try rephrasing.",
                PipelineTimings(
                    retrieval_ms=retrieval_ms,
                    prompt_build_ms=prompt_build_ms,
                    llm_ms=llm_ms,
                    validation_ms=val_ms,
                    total_ms=total_ms,
                ),
                model_used=llm_result.model,
                tokens=TokenUsage(
                    prompt=llm_result.tokens_in,
                    completion=llm_result.tokens_out,
                    total=llm_result.tokens_in + llm_result.tokens_out,
                ),
            )

        LLM_CALLS.labels(outcome="success").inc()
        ASK_PIPELINE_STAGE_DURATION.labels(stage="llm_call").observe(llm_ms / 1000)
        ASK_PIPELINE_STAGE_DURATION.labels(stage="validation").observe(val_ms / 1000)

        # ── Step 5: Execute ───────────────────────────────────────────────────
        exec_start = time.perf_counter()
        try:
            async with self._wh_factory() as wh_session:
                exec_result = await execute_query(
                    wh_session,
                    validated_sql,
                    {"tenant_id": user.tenant_id},
                    timeout_ms=s.warehouse_statement_timeout_ms,
                    row_cap=s.warehouse_row_cap,
                )
        except SqlTimeoutError:
            exec_ms = int((time.perf_counter() - exec_start) * 1000)
            SQL_EXECUTION_ERRORS.labels(reason="timeout").inc()
            total_ms = int((time.perf_counter() - overall_start) * 1000)
            return self._error_result(
                "sql_timeout",
                "Query took too long to complete. Try narrowing the time range or adding filters.",
                PipelineTimings(
                    retrieval_ms=retrieval_ms,
                    prompt_build_ms=prompt_build_ms,
                    llm_ms=llm_ms,
                    validation_ms=val_ms,
                    execution_ms=exec_ms,
                    total_ms=total_ms,
                ),
                model_used=llm_result.model,
            )
        except (WarehouseConnectionError, SqlExecutionError) as exc:
            exec_ms = int((time.perf_counter() - exec_start) * 1000)
            SQL_EXECUTION_ERRORS.labels(reason="other").inc()
            logger.warning(
                "sql.execution_failed",
                prompt_hash=ph,
                error_kind=type(exc).__name__,
                error_code=getattr(exc, "pg_code", None),
            )
            total_ms = int((time.perf_counter() - overall_start) * 1000)
            return self._error_result(
                "sql_execution_error",
                "The query could not be executed. Please try again.",
                PipelineTimings(
                    retrieval_ms=retrieval_ms,
                    prompt_build_ms=prompt_build_ms,
                    llm_ms=llm_ms,
                    validation_ms=val_ms,
                    execution_ms=exec_ms,
                    total_ms=total_ms,
                ),
                model_used=llm_result.model,
            )

        exec_ms = int((time.perf_counter() - exec_start) * 1000)
        ASK_PIPELINE_STAGE_DURATION.labels(stage="execution").observe(exec_ms / 1000)

        # ── Step 6: Chart stage ───────────────────────────────────────────────
        built_chart, llm_chart_ms, chart_build_ms, model_used_chart = (
            await self._run_chart_stage(
                user_prompt=request.prompt,
                exec_result=exec_result,
                sql_assumptions=gen.assumptions,
            )
        )

        total_ms = int((time.perf_counter() - overall_start) * 1000)
        ASK_PIPELINE_DURATION.labels(outcome="data").observe(total_ms / 1000)
        ASK_PIPELINE_OUTCOMES.labels(outcome="data").inc()
        LLM_TOKENS.labels(direction="input", stage="sql").inc(llm_result.tokens_in)
        LLM_TOKENS.labels(direction="output", stage="sql").inc(llm_result.tokens_out)

        logger.info(
            "ask.pipeline_completed",
            request_id=request_id,
            user_id=user.user_id,
            tenant_id=user.tenant_id,
            prompt_hash=ph,
            outcome="data",
            retrieval_latency_ms=retrieval_ms,
            llm_latency_ms=llm_ms,
            sql_execution_ms=exec_ms,
            llm_chart_ms=llm_chart_ms,
            chart_build_ms=chart_build_ms,
            total_latency_ms=total_ms,
            tokens_in=llm_result.tokens_in,
            tokens_out=llm_result.tokens_out,
            row_count=exec_result.row_count,
            truncated=exec_result.truncated,
            sql_hash=_prompt_hash(validated_sql.sql),
            model_used=llm_result.model,
        )

        return AskPipelineResult(
            outcome="data",
            data=exec_result,
            sql=validated_sql.sql,
            assumptions=gen.assumptions,
            timings=PipelineTimings(
                retrieval_ms=retrieval_ms,
                prompt_build_ms=prompt_build_ms,
                llm_ms=llm_ms,
                validation_ms=val_ms,
                execution_ms=exec_ms,
                llm_chart_ms=llm_chart_ms,
                chart_build_ms=chart_build_ms,
                total_ms=total_ms,
            ),
            model_used=llm_result.model,
            model_used_chart=model_used_chart,
            tokens=TokenUsage(
                prompt=llm_result.tokens_in,
                completion=llm_result.tokens_out,
                total=llm_result.tokens_in + llm_result.tokens_out,
            ),
            chart=built_chart,
        )

    async def _generate_and_validate(
        self,
        messages: ChatMessages,
        ph: str,
        allowed_tables: set[QualifiedTableName],
        tenant_scoped_tables: set[QualifiedTableName],
        required_params: set[str],
        retrieval: RetrievalContext,
    ) -> tuple[Any, Any, int, int]:
        """
        Call LLM + validate SQL. Retries once on validation failure.
        Returns (llm_result | None, validated_sql | None, llm_ms, val_ms).
        """
        s = self._settings

        llm_result = None
        validated_sql = None
        llm_ms = 0
        val_ms = 0

        # ── First attempt ─────────────────────────────────────────────────────
        llm_start = time.perf_counter()
        try:
            llm_result = await generate_sql(
                self._client,
                messages,
                model_deployment=s.azure_openai_chat_deployment,
                temperature=s.azure_openai_chat_temperature,
                max_tokens=s.azure_openai_chat_max_tokens,
                timeout_s=s.azure_openai_chat_timeout_seconds,
            )
        except LlmContentFilterError:
            llm_ms = int((time.perf_counter() - llm_start) * 1000)
            logger.warning("ask.content_filter", prompt_hash=ph)
            LLM_CALLS.labels(outcome="content_filter").inc()
            return None, None, llm_ms, val_ms
        except LlmMalformedResponseError as exc:
            llm_ms = int((time.perf_counter() - llm_start) * 1000)
            logger.warning("ask.llm_malformed", prompt_hash=ph, detail=str(exc))
            LLM_CALLS.labels(outcome="malformed_fail").inc()
            return None, None, llm_ms, val_ms
        except (LlmRateLimitError, LlmError) as exc:
            llm_ms = int((time.perf_counter() - llm_start) * 1000)
            logger.warning("ask.llm_error", prompt_hash=ph, error=str(exc))
            return None, None, llm_ms, val_ms

        llm_ms = int((time.perf_counter() - llm_start) * 1000)
        gen = llm_result.sql_generation

        # Non-SQL outcomes — return immediately (no validation needed)
        if gen.needs_clarification or gen.is_out_of_scope or not gen.sql:
            return llm_result, None, llm_ms, val_ms

        # ── Validate ──────────────────────────────────────────────────────────
        val_start = time.perf_counter()
        try:
            validated_sql = validate_sql(
                gen.sql,
                allowed_tables=allowed_tables,
                required_params=required_params,
                tenant_scoped_tables=tenant_scoped_tables,
                max_limit=s.warehouse_row_cap,
            )
            val_ms = int((time.perf_counter() - val_start) * 1000)
            return llm_result, validated_sql, llm_ms, val_ms
        except SqlValidationError as exc:
            val_ms = int((time.perf_counter() - val_start) * 1000)
            SQL_VALIDATION_REJECTIONS.labels(reason=exc.code).inc()
            logger.warning(
                "sql.validation_rejected",
                prompt_hash=ph,
                reason_code=exc.code,
                attempt=1,
            )

            if not s.llm_retry_on_validation_error:
                return llm_result, None, llm_ms, val_ms

            # ── Retry with correction ─────────────────────────────────────────
            correction_messages: ChatMessages = list(messages) + [
                {"role": "assistant", "content": f'{{"sql": {gen.sql!r}}}'},
                {
                    "role": "user",
                    "content": (
                        f"Your previous SQL failed validation: {exc.message}. "
                        "Generate corrected SQL."
                    ),
                },
            ]

            llm_start2 = time.perf_counter()
            try:
                llm_result2 = await generate_sql(
                    self._client,
                    correction_messages,
                    model_deployment=s.azure_openai_chat_deployment,
                    temperature=s.azure_openai_chat_temperature,
                    max_tokens=s.azure_openai_chat_max_tokens,
                    timeout_s=s.azure_openai_chat_timeout_seconds,
                )
                llm_ms += int((time.perf_counter() - llm_start2) * 1000)
            except (LlmError, LlmContentFilterError, LlmMalformedResponseError) as e2:
                llm_ms += int((time.perf_counter() - llm_start2) * 1000)
                logger.warning("ask.llm_retry_failed", prompt_hash=ph, error=str(e2))
                LLM_CALLS.labels(outcome="malformed_retry").inc()
                return llm_result, None, llm_ms, val_ms

            gen2 = llm_result2.sql_generation
            if gen2.needs_clarification or gen2.is_out_of_scope or not gen2.sql:
                return llm_result2, None, llm_ms, val_ms

            val_start2 = time.perf_counter()
            try:
                validated_sql2 = validate_sql(
                    gen2.sql,
                    allowed_tables=allowed_tables,
                    required_params=required_params,
                    tenant_scoped_tables=tenant_scoped_tables,
                    max_limit=s.warehouse_row_cap,
                )
                val_ms += int((time.perf_counter() - val_start2) * 1000)
                return llm_result2, validated_sql2, llm_ms, val_ms
            except SqlValidationError as exc2:
                val_ms += int((time.perf_counter() - val_start2) * 1000)
                SQL_VALIDATION_REJECTIONS.labels(reason=exc2.code).inc()
                logger.warning(
                    "sql.validation_rejected",
                    prompt_hash=ph,
                    reason_code=exc2.code,
                    attempt=2,
                )
                return llm_result2, None, llm_ms, val_ms

    async def _run_chart_stage(
        self,
        *,
        user_prompt: str,
        exec_result: ExecutionResult,
        sql_assumptions: list[str],
    ) -> tuple[BuiltChart, int, int, str | None]:
        """
        Run chart planning + building. Never raises — always falls back to table.
        Returns (built_chart, llm_chart_ms, chart_build_ms, model_used_chart).
        """
        s = self._settings
        user_chart_override = detect_user_chart_override(user_prompt)

        llm_chart_ms = 0
        model_used_chart: str | None = None

        if s.azure_openai_chart_planner_deployment:
            plan_start = time.perf_counter()
            try:
                planned = await plan_chart(
                    client=self._client,
                    user_prompt=user_prompt,
                    execution_result=exec_result,
                    user_chart_override=user_chart_override,
                    model_deployment=s.azure_openai_chart_planner_deployment,
                    temperature=s.chart_planner_temperature,
                    max_tokens=s.chart_planner_max_tokens,
                    timeout_s=s.chart_planner_timeout_seconds,
                    assumptions_from_sql_stage=sql_assumptions or None,
                    sample_rows=s.chart_planner_sample_rows,
                )
                llm_chart_ms = int((time.perf_counter() - plan_start) * 1000)
                CHART_PLANNER_DURATION.labels(outcome="success").observe(llm_chart_ms / 1000)
                LLM_TOKENS.labels(direction="input", stage="chart").inc(planned.tokens_in)
                LLM_TOKENS.labels(direction="output", stage="chart").inc(planned.tokens_out)
                CHART_TYPES.labels(chart_type=planned.plan.chart_type, source="llm").inc()
                model_used_chart = planned.model_used
                chart_plan = planned.plan
            except ChartPlannerContentFilterError:
                llm_chart_ms = int((time.perf_counter() - plan_start) * 1000)
                CHART_PLANNER_DURATION.labels(outcome="content_filter").observe(
                    llm_chart_ms / 1000
                )
                CHART_PLANNER_FALLBACK.labels(reason="failed").inc()
                chart_plan = heuristic_chart_plan(
                    exec_result, user_prompt, user_chart_override=user_chart_override
                )
                CHART_TYPES.labels(chart_type=chart_plan.chart_type, source="heuristic").inc()
            except Exception as exc:
                llm_chart_ms = int((time.perf_counter() - plan_start) * 1000)
                CHART_PLANNER_DURATION.labels(outcome="error").observe(llm_chart_ms / 1000)
                CHART_PLANNER_FALLBACK.labels(reason="failed").inc()
                logger.warning("chart.planner_failed", error=str(exc))
                chart_plan = heuristic_chart_plan(
                    exec_result, user_prompt, user_chart_override=user_chart_override
                )
                CHART_TYPES.labels(chart_type=chart_plan.chart_type, source="heuristic").inc()
        else:
            CHART_PLANNER_FALLBACK.labels(reason="no_deployment").inc()
            chart_plan = heuristic_chart_plan(
                exec_result, user_prompt, user_chart_override=user_chart_override
            )
            CHART_TYPES.labels(chart_type=chart_plan.chart_type, source="heuristic").inc()

        build_start = time.perf_counter()
        built = build_chart(
            chart_plan,
            exec_result,
            pie_max_categories=s.chart_pie_max_categories,
            bar_max_labels=s.chart_bar_max_labeled_categories,
        )
        chart_build_ms = int((time.perf_counter() - build_start) * 1000)
        CHART_BUILDER_DURATION.labels(chart_type=built.chart_type).observe(
            chart_build_ms / 1000
        )

        return built, llm_chart_ms, chart_build_ms, model_used_chart

    @staticmethod
    def _error_result(
        code: str,
        user_message: str,
        timings: PipelineTimings,
        model_used: str | None = None,
        tokens: TokenUsage | None = None,
    ) -> AskPipelineResult:
        ASK_PIPELINE_DURATION.labels(outcome="error").observe(timings.total_ms / 1000)
        ASK_PIPELINE_OUTCOMES.labels(outcome="error").inc()
        return AskPipelineResult(
            outcome="error",
            error_code=code,
            error_message_user_facing=user_message,
            timings=timings,
            model_used=model_used,
            tokens=tokens,
        )
