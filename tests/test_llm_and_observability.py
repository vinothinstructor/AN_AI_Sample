"""Tests for azure_openai.py, tracing.py, and config validation."""
from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest


# ── Azure OpenAI ping ─────────────────────────────────────────────────────────

@pytest.mark.asyncio
async def test_ping_azure_openai_none_client():
    from app.llm.azure_openai import ping_azure_openai

    ok, latency = await ping_azure_openai(None)
    assert ok is False
    assert latency == -1


@pytest.mark.asyncio
async def test_ping_azure_openai_success():
    from app.llm.azure_openai import ping_azure_openai

    mock_client = MagicMock()
    mock_client.models = MagicMock()
    mock_client.models.list = AsyncMock(return_value=[])

    ok, latency = await ping_azure_openai(mock_client)
    assert ok is True
    assert latency >= 0


@pytest.mark.asyncio
async def test_ping_azure_openai_failure():
    from app.llm.azure_openai import ping_azure_openai

    mock_client = MagicMock()
    mock_client.models = MagicMock()
    mock_client.models.list = AsyncMock(side_effect=Exception("connection refused"))

    ok, latency = await ping_azure_openai(mock_client)
    assert ok is False
    assert latency == -1


@pytest.mark.asyncio
async def test_get_async_azure_openai_client_api_key():
    """get_async_azure_openai_client returns an AsyncAzureOpenAI instance with API key."""
    from app.llm.azure_openai import get_async_azure_openai_client

    client = get_async_azure_openai_client(
        endpoint="https://test.openai.azure.com",
        api_version="2024-10-21",
        api_key="fake-key",
        use_managed_identity=False,
        timeout=30,
        max_retries=2,
    )
    from openai import AsyncAzureOpenAI
    assert isinstance(client, AsyncAzureOpenAI)
    await client.close()


def test_get_sync_azure_openai_client_api_key():
    """get_azure_openai_client returns an AzureOpenAI instance with API key."""
    from app.llm.azure_openai import get_azure_openai_client

    client = get_azure_openai_client(
        endpoint="https://test.openai.azure.com",
        api_version="2024-10-21",
        api_key="fake-key",
        use_managed_identity=False,
        timeout=30,
        max_retries=2,
    )
    from openai import AzureOpenAI
    assert isinstance(client, AzureOpenAI)


# ── Tracing ───────────────────────────────────────────────────────────────────

def test_setup_tracing_disabled():
    from app.observability.tracing import setup_tracing

    # Should not raise and should be a no-op
    setup_tracing(service_name="test", otlp_endpoint=None, enabled=False)


def test_shutdown_tracing_noop():
    from app.observability.tracing import shutdown_tracing

    # Should not raise even without a configured provider
    shutdown_tracing()


def test_setup_tracing_enabled_no_endpoint():
    """Enable tracing without OTLP endpoint — no exporter attached."""
    from app.observability.tracing import setup_tracing

    setup_tracing(service_name="test-svc", otlp_endpoint=None, enabled=True)


# ── Config validation ─────────────────────────────────────────────────────────

def test_config_local_does_not_require_keycloak(monkeypatch):
    monkeypatch.delenv("ANALYTICS_AI_KEYCLOAK_JWKS_URI", raising=False)
    monkeypatch.delenv("ANALYTICS_AI_KEYCLOAK_ISSUER", raising=False)
    monkeypatch.setenv("ANALYTICS_AI_ENVIRONMENT", "local")

    from app.config import Settings

    s = Settings()  # must not raise
    assert s.environment == "local"


def test_config_non_local_requires_keycloak():
    from app.config import Settings

    with pytest.raises(Exception):
        Settings(
            environment="dev",
            keycloak_jwks_uri="",
            keycloak_issuer="",
            keycloak_audience="",
            azure_openai_api_key="fake",
        )


def test_config_non_local_requires_aoai_auth():
    from app.config import Settings

    with pytest.raises(Exception):
        Settings(
            environment="dev",
            keycloak_jwks_uri="https://kc.example.com/certs",
            keycloak_issuer="https://kc.example.com",
            keycloak_audience="analytics-ai",
            azure_openai_api_key=None,
            azure_openai_use_managed_identity=False,
        )


def test_config_non_local_managed_identity_ok():
    from app.config import Settings

    s = Settings(
        environment="dev",
        keycloak_jwks_uri="https://kc.example.com/certs",
        keycloak_issuer="https://kc.example.com",
        keycloak_audience="analytics-ai",
        azure_openai_use_managed_identity=True,
    )
    assert s.tracing_enabled is True


def test_config_docs_enabled_default():
    from app.config import Settings

    local = Settings(environment="local")
    assert local.docs_enabled is True

    prod = Settings(
        environment="prod",
        keycloak_jwks_uri="https://kc.example.com/certs",
        keycloak_issuer="https://kc.example.com",
        keycloak_audience="analytics-ai",
        azure_openai_use_managed_identity=True,
    )
    assert prod.docs_enabled is False


# ── Health checks (internal functions) ───────────────────────────────────────

@pytest.mark.asyncio
async def test_check_aoai_health_no_client():
    from app.api.v1.health import _check_azure_openai
    from unittest.mock import MagicMock

    mock_request = MagicMock()
    mock_request.app.state.aoai_client = None

    result = await _check_azure_openai(mock_request)
    assert result["status"] in ("ok", "fail")


@pytest.mark.asyncio
async def test_check_keycloak_jwks_health(mock_jwks_response):
    from app.api.v1.health import _check_keycloak_jwks
    from unittest.mock import MagicMock
    from app.auth.keycloak import KeycloakValidator
    from tests.fixtures.keys import TEST_ISSUER, TEST_AUDIENCE
    from tests.conftest import JWKS_URI

    validator = KeycloakValidator(
        jwks_uri=JWKS_URI,
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
    )
    mock_request = MagicMock()
    mock_request.app.state.keycloak_validator = validator

    result = await _check_keycloak_jwks(mock_request)
    assert result["status"] == "ok"
    assert result["latency_ms"] >= 0


# ── Auth error HTTP mapping ───────────────────────────────────────────────────

def test_auth_error_response_has_code(client, private_key):
    from tests.fixtures.keys import make_token, TEST_ISSUER, TEST_AUDIENCE, TEST_KID

    token = make_token(private_key, exp_offset=-120)
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 401
    detail = resp.json().get("detail", {})
    assert detail.get("error") == "token_expired"
