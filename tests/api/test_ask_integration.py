"""Full HTTP integration tests for POST /api/v1/ask."""
from __future__ import annotations

import os
from datetime import UTC, datetime, timedelta
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from httpx import ASGITransport, AsyncClient

from app.orchestration.schemas import AskPipelineResult, PipelineTimings, TokenUsage
from app.sql.schemas import ExecutedColumn, ExecutionResult
from tests.fixtures.keys import (
    TEST_AUDIENCE,
    TEST_ISSUER,
    TEST_KID,
    _JWKS,
    _PRIVATE_KEY,
    make_token,
)

# ── Constants ──────────────────────────────────────────────────────────────────

JWKS_URI = f"{TEST_ISSUER}/.well-known/jwks.json"
ASK_URL = "/api/v1/ask"
TENANT_ID = "aaaaaaaa-aaaa-aaaa-aaaa-aaaaaaaaaaaa"


# ── Fixtures ───────────────────────────────────────────────────────────────────


def _make_token(tenant_id: str = TENANT_ID, **kwargs: Any) -> str:
    return make_token(_PRIVATE_KEY, kid=TEST_KID, issuer=TEST_ISSUER, audience=TEST_AUDIENCE, tenant_id=tenant_id, **kwargs)


def _data_result() -> AskPipelineResult:
    exec_result = ExecutionResult(
        columns=[ExecutedColumn(name="id", type="string")],
        rows=[{"id": "row-1"}],
        row_count=1,
        truncated=False,
        execution_ms=5,
        sql_executed="SELECT id FROM public.orders WHERE tenant_id = :tenant_id LIMIT 100",
    )
    return AskPipelineResult(
        outcome="data",
        data=exec_result,
        sql="SELECT id FROM public.orders WHERE tenant_id = :tenant_id LIMIT 100",
        assumptions=[],
        timings=PipelineTimings(retrieval_ms=10, llm_ms=200, execution_ms=5, total_ms=250),
        model_used="gpt-4o",
        tokens=TokenUsage(prompt=100, completion=50, total=150),
    )


def _clarification_result() -> AskPipelineResult:
    return AskPipelineResult(
        outcome="clarification",
        clarification_question="Which time range are you interested in?",
        timings=PipelineTimings(retrieval_ms=10, total_ms=10),
        model_used="gpt-4o",
        tokens=TokenUsage(prompt=80, completion=20, total=100),
    )


def _out_of_scope_result() -> AskPipelineResult:
    return AskPipelineResult(
        outcome="out_of_scope",
        timings=PipelineTimings(retrieval_ms=10, total_ms=10),
        model_used="gpt-4o",
    )


def _error_result(code: str = "llm_failed") -> AskPipelineResult:
    return AskPipelineResult(
        outcome="error",
        error_code=code,
        error_message_user_facing="Something went wrong.",
        timings=PipelineTimings(retrieval_ms=10, total_ms=10),
    )


@pytest.fixture
def ask_app(mock_jwks_response):
    """App fixture with all engines configured and JWKS mocked."""
    os.environ.update({
        "ANALYTICS_AI_ENVIRONMENT": "local",
        "ANALYTICS_AI_KEYCLOAK_JWKS_URI": JWKS_URI,
        "ANALYTICS_AI_KEYCLOAK_ISSUER": TEST_ISSUER,
        "ANALYTICS_AI_KEYCLOAK_AUDIENCE": TEST_AUDIENCE,
    })

    from app.auth.keycloak import KeycloakValidator
    from app.config import get_settings
    from app.logging_config import configure_logging
    from app.main import create_app

    get_settings.cache_clear()
    settings = get_settings()
    configure_logging(settings)

    _app = create_app(settings)
    _app.state.startup_complete = True
    _app.state.aoai_client = MagicMock()       # non-None — endpoint guard passes
    _app.state.warehouse_db_engine = MagicMock()
    _app.state.metadata_db_engine = MagicMock()

    validator = KeycloakValidator(
        jwks_uri=JWKS_URI,
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        clock_skew_seconds=30,
    )
    _app.state.keycloak_validator = validator

    return _app


@pytest.fixture
async def ask_client(ask_app) -> AsyncClient:
    async with AsyncClient(transport=ASGITransport(app=ask_app), base_url="http://test") as c:
        yield c


# ── Auth guard tests ───────────────────────────────────────────────────────────


class TestAskAuth:
    async def test_no_auth_returns_401(self, ask_client: AsyncClient):
        resp = await ask_client.post(ASK_URL, json={"prompt": "Show me orders"})
        assert resp.status_code == 401

    async def test_malformed_bearer_returns_401(self, ask_client: AsyncClient):
        resp = await ask_client.post(
            ASK_URL,
            json={"prompt": "Show me orders"},
            headers={"Authorization": "Bearer not-a-jwt"},
        )
        assert resp.status_code == 401

    async def test_expired_token_returns_401(self, ask_client: AsyncClient):
        token = _make_token(exp_offset=-3600)
        resp = await ask_client.post(
            ASK_URL,
            json={"prompt": "Show me orders"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 401

    async def test_wrong_audience_returns_401(self, ask_client: AsyncClient):
        token = make_token(
            _PRIVATE_KEY, kid=TEST_KID, issuer=TEST_ISSUER, audience="wrong-audience"
        )
        resp = await ask_client.post(
            ASK_URL,
            json={"prompt": "Show me orders"},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 401


# ── Request validation tests ──────────────────────────────────────────────────


class TestAskRequestValidation:
    async def test_empty_prompt_returns_422(self, ask_client: AsyncClient):
        token = _make_token()
        resp = await ask_client.post(
            ASK_URL,
            json={"prompt": ""},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 422

    async def test_prompt_too_long_returns_422(self, ask_client: AsyncClient):
        token = _make_token()
        resp = await ask_client.post(
            ASK_URL,
            json={"prompt": "x" * 2001},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 422

    async def test_missing_prompt_field_returns_422(self, ask_client: AsyncClient):
        token = _make_token()
        resp = await ask_client.post(
            ASK_URL,
            json={},
            headers={"Authorization": f"Bearer {token}"},
        )
        assert resp.status_code == 422


# ── Engine guard tests ─────────────────────────────────────────────────────────


class TestEngineGuards:
    async def test_no_aoai_client_returns_error_response(self, mock_jwks_response):
        """With aoai_client=None the endpoint returns 200 with type=error."""
        os.environ.update({
            "ANALYTICS_AI_ENVIRONMENT": "local",
            "ANALYTICS_AI_KEYCLOAK_JWKS_URI": JWKS_URI,
            "ANALYTICS_AI_KEYCLOAK_ISSUER": TEST_ISSUER,
            "ANALYTICS_AI_KEYCLOAK_AUDIENCE": TEST_AUDIENCE,
        })
        from app.auth.keycloak import KeycloakValidator
        from app.config import get_settings
        from app.main import create_app

        get_settings.cache_clear()
        settings = get_settings()
        _app = create_app(settings)
        _app.state.startup_complete = True
        _app.state.aoai_client = None   # missing
        _app.state.warehouse_db_engine = MagicMock()
        _app.state.metadata_db_engine = MagicMock()
        validator = KeycloakValidator(jwks_uri=JWKS_URI, issuer=TEST_ISSUER, audience=TEST_AUDIENCE)
        _app.state.keycloak_validator = validator

        token = _make_token()
        async with AsyncClient(transport=ASGITransport(app=_app), base_url="http://test") as client:
            resp = await client.post(
                ASK_URL,
                json={"prompt": "Show me orders"},
                headers={"Authorization": f"Bearer {token}"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "error"

    async def test_no_warehouse_engine_returns_error_response(self, mock_jwks_response):
        os.environ.update({
            "ANALYTICS_AI_ENVIRONMENT": "local",
            "ANALYTICS_AI_KEYCLOAK_JWKS_URI": JWKS_URI,
            "ANALYTICS_AI_KEYCLOAK_ISSUER": TEST_ISSUER,
            "ANALYTICS_AI_KEYCLOAK_AUDIENCE": TEST_AUDIENCE,
        })
        from app.auth.keycloak import KeycloakValidator
        from app.config import get_settings
        from app.main import create_app

        get_settings.cache_clear()
        settings = get_settings()
        _app = create_app(settings)
        _app.state.startup_complete = True
        _app.state.aoai_client = MagicMock()
        _app.state.warehouse_db_engine = None   # missing
        _app.state.metadata_db_engine = MagicMock()
        validator = KeycloakValidator(jwks_uri=JWKS_URI, issuer=TEST_ISSUER, audience=TEST_AUDIENCE)
        _app.state.keycloak_validator = validator

        token = _make_token()
        async with AsyncClient(transport=ASGITransport(app=_app), base_url="http://test") as client:
            resp = await client.post(
                ASK_URL,
                json={"prompt": "Show me orders"},
                headers={"Authorization": f"Bearer {token}"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "error"


# ── Pipeline outcome mapping tests ─────────────────────────────────────────────


class TestAskOutcomes:
    async def test_data_outcome_mapped_correctly(self, ask_client: AsyncClient):
        token = _make_token()
        mock_service = AsyncMock()
        mock_service.ask = AsyncMock(return_value=_data_result())

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show me orders"},
                headers={"Authorization": f"Bearer {token}"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "data"
        assert body["data"] is not None
        assert body["sql"] is not None
        assert body["model_used"] == "gpt-4o"
        assert body["tokens_consumed"]["prompt"] == 100

    async def test_clarification_outcome_mapped_correctly(self, ask_client: AsyncClient):
        token = _make_token()
        mock_service = AsyncMock()
        mock_service.ask = AsyncMock(return_value=_clarification_result())

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Ambiguous question"},
                headers={"Authorization": f"Bearer {token}"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "clarification"
        assert body["content"] == "Which time range are you interested in?"

    async def test_out_of_scope_mapped_to_text_type(self, ask_client: AsyncClient):
        token = _make_token()
        mock_service = AsyncMock()
        mock_service.ask = AsyncMock(return_value=_out_of_scope_result())

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "What is the weather?"},
                headers={"Authorization": f"Bearer {token}"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "text"
        assert "analytics" in body["content"].lower()

    async def test_error_outcome_mapped_correctly(self, ask_client: AsyncClient):
        token = _make_token()
        mock_service = AsyncMock()
        mock_service.ask = AsyncMock(return_value=_error_result())

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show me orders"},
                headers={"Authorization": f"Bearer {token}"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["type"] == "error"
        assert body["content"] == "Something went wrong."

    async def test_request_id_always_present(self, ask_client: AsyncClient):
        token = _make_token()
        mock_service = AsyncMock()
        mock_service.ask = AsyncMock(return_value=_data_result())

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show me orders"},
                headers={"Authorization": f"Bearer {token}"},
            )

        assert resp.status_code == 200
        body = resp.json()
        assert body["request_id"]  # non-empty

    async def test_timings_present_on_data_outcome(self, ask_client: AsyncClient):
        token = _make_token()
        mock_service = AsyncMock()
        mock_service.ask = AsyncMock(return_value=_data_result())

        with patch("app.api.v1.ask._get_ask_service", return_value=mock_service):
            resp = await ask_client.post(
                ASK_URL,
                json={"prompt": "Show me orders"},
                headers={"Authorization": f"Bearer {token}"},
            )

        body = resp.json()
        assert body["timings"] is not None
        assert body["timings"]["total_ms"] == 250
