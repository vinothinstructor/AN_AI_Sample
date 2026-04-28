"""Unit tests for app.llm.chat — Azure OpenAI wrapper with mocked _call_api."""
from __future__ import annotations

import json
from unittest.mock import AsyncMock, patch

import httpx
import pytest
from openai import RateLimitError

from app.llm.chat import (
    LlmContentFilterError,
    LlmMalformedResponseError,
    LlmRateLimitError,
    generate_sql,
)
from app.llm.schemas import LlmSqlGeneration

# ── Helpers ────────────────────────────────────────────────────────────────────

_DEPLOYMENT = "gpt-4o"
_BASE_CALL_KW = {
    "model_deployment": _DEPLOYMENT,
    "temperature": 0.0,
    "max_tokens": 800,
    "timeout_s": 30,
}


def _sql_payload(sql: str = "SELECT id FROM public.orders WHERE tenant_id = :tenant_id") -> str:
    return json.dumps({"sql": sql, "needs_clarification": False, "is_out_of_scope": False, "assumptions": []})


def _clarification_payload(question: str = "What time range?") -> str:
    return json.dumps({
        "sql": None,
        "needs_clarification": True,
        "clarification_question": question,
        "is_out_of_scope": False,
        "assumptions": [],
    })


def _out_of_scope_payload() -> str:
    return json.dumps({
        "sql": None,
        "needs_clarification": False,
        "is_out_of_scope": True,
        "assumptions": [],
    })


def _api_return(payload: str, *, finish_reason: str = "stop") -> tuple[str, str, str, int, int]:
    return payload, _DEPLOYMENT, finish_reason, 100, 50


def _dummy_client() -> AsyncMock:
    return AsyncMock()


# ── Happy path ────────────────────────────────────────────────────────────────


class TestGenerateSqlHappyPath:
    async def test_returns_llm_sql_generation(self):
        with patch("app.llm.chat._call_api", new=AsyncMock(return_value=_api_return(_sql_payload()))) as mock:
            result = await generate_sql(_dummy_client(), [{"role": "user", "content": "q"}], **_BASE_CALL_KW)

        assert isinstance(result, LlmSqlGeneration)
        assert result.sql_generation.sql is not None
        assert "SELECT" in result.sql_generation.sql

    async def test_tokens_are_populated(self):
        with patch("app.llm.chat._call_api", new=AsyncMock(return_value=_api_return(_sql_payload()))):
            result = await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)

        assert result.tokens_in == 100
        assert result.tokens_out == 50

    async def test_model_name_propagated(self):
        with patch("app.llm.chat._call_api", new=AsyncMock(return_value=_api_return(_sql_payload()))):
            result = await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)

        assert result.model == _DEPLOYMENT

    async def test_clarification_response_returned(self):
        with patch("app.llm.chat._call_api", new=AsyncMock(return_value=_api_return(_clarification_payload()))):
            result = await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)

        assert result.sql_generation.needs_clarification is True
        assert result.sql_generation.clarification_question == "What time range?"

    async def test_out_of_scope_response_returned(self):
        with patch("app.llm.chat._call_api", new=AsyncMock(return_value=_api_return(_out_of_scope_payload()))):
            result = await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)

        assert result.sql_generation.is_out_of_scope is True

    async def test_latency_ms_positive(self):
        with patch("app.llm.chat._call_api", new=AsyncMock(return_value=_api_return(_sql_payload()))):
            result = await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)

        assert result.latency_ms >= 0


# ── Content filter ─────────────────────────────────────────────────────────────


class TestContentFilter:
    async def test_content_filter_raises_immediately(self):
        filtered = _api_return("", finish_reason="content_filter")
        with patch("app.llm.chat._call_api", new=AsyncMock(return_value=filtered)):
            with pytest.raises(LlmContentFilterError):
                await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)

    async def test_content_filter_on_retry_raises(self):
        """First call: bad JSON; retry: content_filter → LlmContentFilterError."""
        first = _api_return("not-json")
        second = _api_return("", finish_reason="content_filter")
        with patch("app.llm.chat._call_api", new=AsyncMock(side_effect=[first, second])):
            with pytest.raises(LlmContentFilterError):
                await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)


# ── Malformed response ─────────────────────────────────────────────────────────


class TestMalformedResponse:
    async def test_first_malformed_triggers_retry(self):
        """Bad JSON on first call, valid on retry → success."""
        first = _api_return("not json at all")
        second = _api_return(_sql_payload())
        with patch("app.llm.chat._call_api", new=AsyncMock(side_effect=[first, second])):
            result = await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)

        assert result.sql_generation.sql is not None

    async def test_retry_tokens_accumulated(self):
        """Tokens from both calls are summed in the returned result."""
        first = _api_return("not json")
        second = (_sql_payload(), _DEPLOYMENT, "stop", 200, 80)
        with patch("app.llm.chat._call_api", new=AsyncMock(side_effect=[first, second])):
            result = await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)

        # tokens_in = first(100) + second(200), tokens_out = first(50) + second(80)
        assert result.tokens_in == 100 + 200
        assert result.tokens_out == 50 + 80

    async def test_both_malformed_raises_llm_malformed_response_error(self):
        """Bad JSON on both attempts → LlmMalformedResponseError."""
        bad = _api_return("{invalid}")
        with patch("app.llm.chat._call_api", new=AsyncMock(side_effect=[bad, bad])):
            with pytest.raises(LlmMalformedResponseError) as exc_info:
                await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)

        assert exc_info.value.raw_truncated  # non-empty truncated raw

    async def test_schema_violation_raises_malformed(self):
        """Valid JSON that fails Pydantic schema (no outcome set) → malformed on both attempts."""
        # Both sql and needs_clarification and is_out_of_scope are all false (zero outcomes)
        payload = json.dumps({"sql": None, "needs_clarification": False, "is_out_of_scope": False, "assumptions": []})
        bad = _api_return(payload)
        with patch("app.llm.chat._call_api", new=AsyncMock(side_effect=[bad, bad])):
            with pytest.raises(LlmMalformedResponseError):
                await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)


# ── Rate limit ────────────────────────────────────────────────────────────────


class TestRateLimit:
    async def test_rate_limit_error_raised_as_llm_rate_limit(self):
        rate_err = RateLimitError(
            message="rate limited",
            response=httpx.Response(429, request=httpx.Request("POST", "https://api.openai.com")),
            body=None,
        )
        with patch("app.llm.chat._call_api", new=AsyncMock(side_effect=rate_err)):
            with pytest.raises(LlmRateLimitError):
                await generate_sql(_dummy_client(), [], **_BASE_CALL_KW)
