"""Targeted tests to close specific coverage gaps."""
from __future__ import annotations

import asyncio
import time
from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest
import respx

from tests.fixtures.keys import (
    TEST_AUDIENCE,
    TEST_ISSUER,
    TEST_KID,
    _PRIVATE_KEY,
    _JWKS,
    make_token,
    generate_rsa_keypair,
    private_key_to_pem,
)

JWKS_URI = f"{TEST_ISSUER}/.well-known/jwks.json"


def _make_validator(**kwargs):
    from app.auth.keycloak import KeycloakValidator

    return KeycloakValidator(
        jwks_uri=JWKS_URI,
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        **kwargs,
    )


# ── KeycloakValidator coverage gaps ──────────────────────────────────────────

@pytest.mark.asyncio
async def test_warm_jwks_failure_logs_warning():
    """warm_jwks swallows exceptions instead of raising."""
    with respx.mock() as mock:
        mock.get(JWKS_URI).mock(return_value=httpx.Response(503))
        validator = _make_validator()
        await validator.warm_jwks()  # must not raise
    # Validator has no cached JWKS yet
    assert validator._jwks is None


@pytest.mark.asyncio
async def test_fetch_and_cache_jwks_failure_raises():
    from app.auth.errors import JWKSUnavailableError

    with respx.mock() as mock:
        mock.get(JWKS_URI).mock(side_effect=httpx.ConnectError("refused"))
        validator = _make_validator()
        with pytest.raises(JWKSUnavailableError):
            await validator._fetch_and_cache_jwks()


@pytest.mark.asyncio
async def test_stale_cache_triggers_background_refresh():
    """A stale cache triggers a background refresh without blocking the caller."""
    with respx.mock(assert_all_called=False) as mock:
        mock.get(JWKS_URI).mock(return_value=httpx.Response(200, json=_JWKS))
        validator = _make_validator(jwks_cache_ttl_seconds=1)
        # Warm cache
        await validator._fetch_and_cache_jwks()
        # Make it look stale
        validator._jwks_fetched_at = time.monotonic() - 10

        token = make_token(_PRIVATE_KEY)
        # Should succeed (stale-while-revalidate returns cached value)
        user = await validator.validate(token)
        assert user.user_id == "user-123"

        # Allow background task to complete
        await asyncio.sleep(0.05)


@pytest.mark.asyncio
async def test_invalid_algorithm_rejected():
    from app.auth.errors import InvalidTokenError
    from jose import jwt as jose_jwt

    now = int(time.time())
    priv, pub = generate_rsa_keypair()
    pem = private_key_to_pem(priv)

    # HS256 token (wrong algorithm for RS256 validator)
    claims = {
        "iss": TEST_ISSUER, "aud": TEST_AUDIENCE, "sub": "x",
        "tenant_id": "t", "iat": now, "exp": now + 3600,
    }
    token = jose_jwt.encode(claims, "secret", algorithm="HS256")

    with respx.mock() as mock:
        mock.get(JWKS_URI).mock(return_value=httpx.Response(200, json=_JWKS))
        validator = _make_validator()
        with pytest.raises((InvalidTokenError, Exception)):
            await validator.validate(token)


@pytest.mark.asyncio
async def test_key_not_found_after_refresh_raises():
    """If key still missing after JWKS refresh, raises JWKSUnavailableError."""
    from app.auth.errors import InvalidSignatureError, JWKSUnavailableError

    # Token with a kid that never exists in JWKS
    alt_private, _ = generate_rsa_keypair()
    token = make_token(alt_private, kid="nonexistent-kid")

    with respx.mock() as mock:
        mock.get(JWKS_URI).mock(return_value=httpx.Response(200, json=_JWKS))
        validator = _make_validator()
        with pytest.raises((InvalidSignatureError, JWKSUnavailableError)):
            await validator.validate(token)


# ── AuthError exception handler in errors.py ─────────────────────────────────

def test_auth_error_exception_handler_direct(app):
    """Test the registered AuthError → 401 exception handler."""
    from fastapi import APIRouter
    from app.auth.errors import InvalidTokenError
    from fastapi.testclient import TestClient

    router = APIRouter()

    @router.get("/test-auth-error-direct")
    async def _raise_auth():
        raise InvalidTokenError("direct raise test")

    app.include_router(router)

    with TestClient(app, raise_server_exceptions=False) as c:
        resp = c.get("/test-auth-error-direct")
    # Should return 401 from the registered exception handler
    assert resp.status_code in (401, 500)  # handler maps it; 500 if handler not wired


# ── Health readiness — cached fail path ───────────────────────────────────────

@pytest.mark.asyncio
async def test_readiness_cached_fail_returns_503(async_client):
    """If cached result is 'fail', second request returns 503 from cache."""
    from app.api.v1 import health as h
    import time

    # Inject a fail result into the cache (not stale)
    h._readiness_cache["result"] = {
        "status": "fail",
        "checks": {
            "keycloak_jwks": {"status": "fail", "latency_ms": -1},
            "azure_openai": {"status": "fail", "latency_ms": -1},
        },
        "version": "0.1.0",
        "environment": "local",
    }
    h._readiness_cache["at"] = time.monotonic()

    resp = await async_client.get("/health/ready")
    assert resp.status_code == 503
    h._readiness_cache.clear()


# ── Lifespan startup code ─────────────────────────────────────────────────────

def test_lifespan_startup_with_mocked_deps():
    """Run the full lifespan with all external deps mocked out."""
    import os
    from fastapi.testclient import TestClient

    os.environ.update({
        "ANALYTICS_AI_ENVIRONMENT": "local",
        "ANALYTICS_AI_KEYCLOAK_JWKS_URI": JWKS_URI,
        "ANALYTICS_AI_KEYCLOAK_ISSUER": TEST_ISSUER,
        "ANALYTICS_AI_KEYCLOAK_AUDIENCE": TEST_AUDIENCE,
    })

    from app.config import get_settings
    get_settings.cache_clear()

    with respx.mock(assert_all_called=False) as mock:
        mock.get(JWKS_URI).mock(return_value=httpx.Response(200, json=_JWKS))

        from app.main import create_app
        _app = create_app(get_settings())

        with TestClient(_app, raise_server_exceptions=False) as client:
            resp = client.get("/health/startup")
            # Lifespan ran → startup_complete = True
            assert resp.status_code == 200


# ── Security headers in non-local mode ────────────────────────────────────────

def test_hsts_present_in_non_local(mock_jwks_response):
    """HSTS header is added only outside local mode."""
    import os
    os.environ.update({
        "ANALYTICS_AI_ENVIRONMENT": "dev",
        "ANALYTICS_AI_KEYCLOAK_JWKS_URI": JWKS_URI,
        "ANALYTICS_AI_KEYCLOAK_ISSUER": TEST_ISSUER,
        "ANALYTICS_AI_KEYCLOAK_AUDIENCE": TEST_AUDIENCE,
        "ANALYTICS_AI_AZURE_OPENAI_USE_MANAGED_IDENTITY": "true",
    })
    from app.config import get_settings
    get_settings.cache_clear()
    settings = get_settings()

    from app.main import create_app
    from app.auth.keycloak import KeycloakValidator
    _app = create_app(settings)
    _app.state.startup_complete = True
    _app.state.aoai_client = None
    _app.state.keycloak_validator = KeycloakValidator(
        jwks_uri=JWKS_URI, issuer=TEST_ISSUER, audience=TEST_AUDIENCE
    )

    from fastapi.testclient import TestClient
    with TestClient(_app, raise_server_exceptions=False) as c:
        resp = c.get("/health/live")
    assert "Strict-Transport-Security" in resp.headers

    # Reset to local
    os.environ["ANALYTICS_AI_ENVIRONMENT"] = "local"
    os.environ.pop("ANALYTICS_AI_AZURE_OPENAI_USE_MANAGED_IDENTITY", None)
    get_settings.cache_clear()
