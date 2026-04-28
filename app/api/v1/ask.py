from __future__ import annotations

from typing import Annotated

import structlog
from fastapi import APIRouter, Depends, Request

from app.auth.dependencies import get_current_user
from app.auth.models import UserContext
from app.models.api import AskRequest, AskResponse, PipelineTimings, TokenUsage
from app.orchestration.schemas import AskPipelineResult

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

router = APIRouter(prefix="/api/v1", tags=["ask"])


def _pipeline_result_to_response(
    result: AskPipelineResult, request_id: str
) -> AskResponse:
    """Map AskPipelineResult → AskResponse."""
    timings = PipelineTimings(
        retrieval_ms=result.timings.retrieval_ms,
        prompt_build_ms=result.timings.prompt_build_ms,
        llm_ms=result.timings.llm_ms,
        validation_ms=result.timings.validation_ms,
        execution_ms=result.timings.execution_ms,
        llm_chart_ms=result.timings.llm_chart_ms,
        chart_build_ms=result.timings.chart_build_ms,
        total_ms=result.timings.total_ms,
    )
    tokens = (
        TokenUsage(
            prompt=result.tokens.prompt,
            completion=result.tokens.completion,
            total=result.tokens.total,
        )
        if result.tokens
        else None
    )

    if result.outcome == "data":
        chart = result.chart
        return AskResponse(
            type="data",
            data=result.data.model_dump() if result.data else None,
            chart_spec=chart.echarts_option if chart else None,
            chart_type=chart.chart_type if chart else None,
            summary=chart.summary if chart else None,
            notes=chart.notes if chart else [],
            sql=result.sql,
            assumptions=result.assumptions,
            request_id=request_id,
            model_used=result.model_used,
            tokens_consumed=tokens,
            timings=timings,
        )

    if result.outcome == "clarification":
        return AskResponse(
            type="clarification",
            content=result.clarification_question,
            request_id=request_id,
            model_used=result.model_used,
            tokens_consumed=tokens,
            timings=timings,
        )

    if result.outcome == "out_of_scope":
        return AskResponse(
            type="text",
            content="I can only answer questions about your analytics data.",
            request_id=request_id,
            model_used=result.model_used,
            timings=timings,
        )

    # outcome == "error"
    return AskResponse(
        type="error",
        content=result.error_message_user_facing or "An unexpected error occurred.",
        request_id=request_id,
        model_used=result.model_used,
        tokens_consumed=tokens,
        timings=timings,
    )


def _get_ask_service(request: Request):  # type: ignore[no-untyped-def]
    """Build AskService from app state. Raises 503 if warehouse DB not configured."""
    from app.config import get_settings
    from app.orchestration.ask_service import AskService
    from app.rag.database import make_metadata_db_session_factory
    from app.sql.database import make_warehouse_db_session_factory

    settings = get_settings()
    aoai_client = request.app.state.aoai_client
    metadata_engine = request.app.state.metadata_db_engine
    warehouse_engine = request.app.state.warehouse_db_engine

    return AskService(
        aoai_client=aoai_client,
        metadata_session_factory=make_metadata_db_session_factory(metadata_engine),
        warehouse_session_factory=make_warehouse_db_session_factory(warehouse_engine),
        settings=settings,
    )


@router.post(
    "/ask",
    response_model=AskResponse,
    summary="Ask a natural-language analytics question",
)
async def ask(
    request: Request,
    body: AskRequest,
    user: Annotated[UserContext, Depends(get_current_user)],
) -> AskResponse:
    # TODO(Phase 7): apply rate limit here
    request_id: str = request.state.request_id

    logger.info(
        "ask_received",
        request_id=request_id,
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        prompt_length=len(body.prompt),
        conversation_id=body.conversation_id,
    )
    logger.debug("ask_prompt_text", prompt=body.prompt, request_id=request_id)

    # Check that required app state is initialised
    if getattr(request.app.state, "aoai_client", None) is None:
        logger.warning("ask_no_aoai_client", request_id=request_id)
        return AskResponse(
            type="error",
            content="AI service is not configured. Please contact support.",
            request_id=request_id,
        )

    if getattr(request.app.state, "warehouse_db_engine", None) is None:
        logger.warning("ask_no_warehouse_engine", request_id=request_id)
        return AskResponse(
            type="error",
            content="Data warehouse is not configured. Please contact support.",
            request_id=request_id,
        )

    if getattr(request.app.state, "metadata_db_engine", None) is None:
        logger.warning("ask_no_metadata_engine", request_id=request_id)
        return AskResponse(
            type="error",
            content="Metadata service is not configured. Please contact support.",
            request_id=request_id,
        )

    service = _get_ask_service(request)
    result = await service.ask(user, body, request_id)
    return _pipeline_result_to_response(result, request_id)
