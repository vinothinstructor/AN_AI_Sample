from __future__ import annotations

import hashlib
import json
import time

import structlog
from openai import AsyncAzureOpenAI, RateLimitError
from openai import APIError as OpenAIAPIError
from pydantic import ValidationError
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.llm.prompt_builder import ChatMessages
from app.llm.schemas import LlmSqlGeneration, SqlGenerationResponse

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

_CORRECTION_MESSAGE = (
    "Your previous response was invalid. "
    "Return only valid JSON matching the required schema. "
    "Do not include any prose, markdown, or code fences."
)


class LlmError(Exception):
    """Base class for LLM wrapper errors."""


class LlmMalformedResponseError(LlmError):
    def __init__(self, detail: str, raw_truncated: str) -> None:
        super().__init__(detail)
        self.raw_truncated = raw_truncated


class LlmContentFilterError(LlmError):
    pass


class LlmRateLimitError(LlmError):
    pass


def _prompt_hash(messages: ChatMessages) -> str:
    content = json.dumps(messages, sort_keys=True)
    return hashlib.sha256(content.encode()).hexdigest()[:16]


def _parse_response(raw: str) -> SqlGenerationResponse:
    """Parse and validate the LLM JSON response."""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON: {exc}") from exc
    try:
        return SqlGenerationResponse.model_validate(data)
    except ValidationError as exc:
        raise ValueError(f"Schema validation failed: {exc}") from exc


@retry(
    retry=retry_if_exception_type((RateLimitError, OpenAIAPIError)),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(3),
    reraise=True,
)
async def _call_api(
    client: AsyncAzureOpenAI,
    messages: ChatMessages,
    *,
    model_deployment: str,
    temperature: float,
    max_tokens: int,
    timeout_s: int,
) -> tuple[str, str, str, int, int]:
    """
    Call the chat completions API with retry.
    Returns (content, model, finish_reason, tokens_in, tokens_out).
    """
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


async def generate_sql(
    client: AsyncAzureOpenAI,
    messages: ChatMessages,
    *,
    model_deployment: str,
    temperature: float = 0.0,
    max_tokens: int = 800,
    timeout_s: int = 30,
) -> LlmSqlGeneration:
    """
    Call Azure OpenAI to generate SQL, with one malformed-response retry.

    Raises:
        LlmContentFilterError — content filter triggered, no retry
        LlmMalformedResponseError — response invalid after 2 attempts
        LlmRateLimitError — rate limited after tenacity retries exhausted
    """
    ph = _prompt_hash(messages)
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
        raise LlmRateLimitError(str(exc)) from exc

    latency_ms = int((time.perf_counter() - start) * 1000)
    logger.info(
        "llm.call_completed",
        prompt_hash=ph,
        model=model,
        tokens_in=tok_in,
        tokens_out=tok_out,
        latency_ms=latency_ms,
        finish_reason=finish_reason,
    )
    logger.debug("llm.response_content", prompt_hash=ph, content=content[:2000])

    if finish_reason == "content_filter":
        raise LlmContentFilterError("Content was filtered by the safety system.")

    # ── First parse attempt ───────────────────────────────────────────────────
    try:
        parsed = _parse_response(content)
        return LlmSqlGeneration(
            sql_generation=parsed,
            model=model,
            tokens_in=tok_in,
            tokens_out=tok_out,
            latency_ms=latency_ms,
            finish_reason=finish_reason,
        )
    except ValueError:
        pass  # fall through to one retry

    # ── Retry with correction message ─────────────────────────────────────────
    logger.warning("llm.response_malformed", prompt_hash=ph, attempt=1)
    retry_messages: ChatMessages = list(messages) + [
        {"role": "assistant", "content": content},
        {"role": "user", "content": _CORRECTION_MESSAGE},
    ]

    start2 = time.perf_counter()
    try:
        content2, model2, finish_reason2, tok_in2, tok_out2 = await _call_api(
            client,
            retry_messages,
            model_deployment=model_deployment,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout_s=timeout_s,
        )
    except RateLimitError as exc:
        raise LlmRateLimitError(str(exc)) from exc

    latency_ms2 = int((time.perf_counter() - start2) * 1000)
    logger.info(
        "llm.retry_call_completed",
        prompt_hash=ph,
        tokens_in=tok_in2,
        tokens_out=tok_out2,
        latency_ms=latency_ms2,
    )

    if finish_reason2 == "content_filter":
        raise LlmContentFilterError("Content was filtered by the safety system (retry).")

    try:
        parsed2 = _parse_response(content2)
        return LlmSqlGeneration(
            sql_generation=parsed2,
            model=model2,
            tokens_in=tok_in + tok_in2,
            tokens_out=tok_out + tok_out2,
            latency_ms=latency_ms + latency_ms2,
            finish_reason=finish_reason2,
        )
    except ValueError as exc:
        logger.warning("llm.response_malformed", prompt_hash=ph, attempt=2)
        raw_trunc = (content2 or content)[:500]
        raise LlmMalformedResponseError(
            f"LLM returned invalid response after 2 attempts: {exc}", raw_truncated=raw_trunc
        ) from exc
