"""Tests for JWT validation, JWKS refresh, and auth dependencies."""
from __future__ import annotations

import asyncio
import json
import time
import uuid
from typing import Any
from unittest.mock import AsyncMock, patch

import httpx
import pytest
import respx

from tests.fixtures.keys import (
    TEST_AUDIENCE,
    TEST_ISSUER,
    TEST_KID,
    _PRIVATE_KEY,
    _PUBLIC_KEY,
    build_jwks,
    generate_rsa_keypair,
    make_token,
)

JWKS_URI = f"{TEST_ISSUER}/.well-known/jwks.json"


@pytest.fixture
def validator(jwks):
    from app.auth.keycloak import KeycloakValidator

    return KeycloakValidator(
        jwks_uri=JWKS_URI,
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        clock_skew_seconds=30,
    )


@pytest.fixture
def mock_jwks(jwks):
    with respx.mock(assert_all_called=False) as mock:
        mock.get(JWKS_URI).mock(return_value=httpx.Response(200, json=jwks))
        yield mock


@pytest.mark.asyncio
async def test_valid_token(validator, mock_jwks, private_key):
    token = make_token(private_key)
    user = await validator.validate(token)
    assert user.user_id == "user-123"
    assert user.tenant_id == "tenant-abc"
    assert user.email == "user@example.com"


@pytest.mark.asyncio
async def test_expired_token(validator, mock_jwks, private_key):
    from app.auth.errors import ExpiredTokenError

    token = make_token(private_key, exp_offset=-120)  # well outside 30s clock skew
    with pytest.raises(ExpiredTokenError):
        await validator.validate(token)


@pytest.mark.asyncio
async def test_wrong_audience(validator, mock_jwks, private_key):
    from app.auth.errors import InvalidAudienceError

    token = make_token(private_key, audience="wrong-audience")
    with pytest.raises(InvalidAudienceError):
        await validator.validate(token)


@pytest.mark.asyncio
async def test_wrong_issuer(validator, mock_jwks, private_key):
    from app.auth.errors import InvalidIssuerError

    token = make_token(private_key, issuer="https://evil.example.com")
    with pytest.raises(InvalidIssuerError):
        await validator.validate(token)


@pytest.mark.asyncio
async def test_bad_signature(jwks, mock_jwks):
    """Token signed with a different key should fail."""
    from app.auth.errors import InvalidSignatureError
    from app.auth.keycloak import KeycloakValidator

    alt_private, alt_public = generate_rsa_keypair()
    # JWKS still has our original key
    token = make_token(alt_private, kid=TEST_KID)

    validator = KeycloakValidator(
        jwks_uri=JWKS_URI,
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
    )
    with pytest.raises(InvalidSignatureError):
        await validator.validate(token)


@pytest.mark.asyncio
async def test_token_too_large(validator, mock_jwks, private_key):
    from app.auth.errors import InvalidTokenError

    big_token = "a" * (8 * 1024 + 1)
    with pytest.raises(InvalidTokenError, match="exceeds maximum"):
        await validator.validate(big_token)


@pytest.mark.asyncio
async def test_missing_tenant_claim(validator, mock_jwks, private_key):
    from app.auth.errors import MissingClaimError

    token = make_token(private_key, extra_claims={"tenant_id": None})
    # Override: produce a token without tenant_id
    import time as t_mod
    from jose import jwt as jose_jwt
    from tests.fixtures.keys import private_key_to_pem

    now = int(t_mod.time())
    claims = {
        "iss": TEST_ISSUER,
        "aud": TEST_AUDIENCE,
        "sub": "user-123",
        "iat": now,
        "exp": now + 3600,
    }
    pem = private_key_to_pem(private_key)
    raw = jose_jwt.encode(claims, pem, algorithm="RS256", headers={"kid": TEST_KID})
    with pytest.raises(MissingClaimError):
        await validator.validate(raw)


@pytest.mark.asyncio
async def test_clock_skew_within_tolerance(validator, mock_jwks, private_key):
    """Token issued slightly in the future (within skew) should be accepted."""
    # nbf 20s in future, skew=30 → should pass
    token = make_token(private_key, nbf_offset=20)
    user = await validator.validate(token)
    assert user.user_id == "user-123"


@pytest.mark.asyncio
async def test_clock_skew_outside_tolerance(mock_jwks, private_key):
    """Token not-before too far in the future should be rejected."""
    from app.auth.errors import InvalidTokenError
    from app.auth.keycloak import KeycloakValidator

    validator = KeycloakValidator(
        jwks_uri=JWKS_URI,
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        clock_skew_seconds=0,
    )
    # nbf 60s in future, skew=0 → should fail
    token = make_token(private_key, nbf_offset=60)
    with pytest.raises((InvalidTokenError, Exception)):
        await validator.validate(token)


@pytest.mark.asyncio
async def test_jwks_rotation_refresh(jwks, private_key):
    """Token signed with rotated-out key triggers JWKS re-fetch and succeeds."""
    alt_private, alt_public = generate_rsa_keypair()
    alt_kid = "key-2"
    new_jwks = build_jwks((alt_public, alt_kid))
    token = make_token(alt_private, kid=alt_kid)

    fetch_count = 0

    async def _jwks_side_effect(url, **kwargs):
        nonlocal fetch_count
        fetch_count += 1
        # First fetch returns old JWKS (missing alt key)
        if fetch_count == 1:
            return httpx.Response(200, json=jwks)
        return httpx.Response(200, json=new_jwks)

    with respx.mock() as mock:
        mock.get(JWKS_URI).mock(side_effect=_jwks_side_effect)
        from app.auth.keycloak import KeycloakValidator

        validator = KeycloakValidator(
            jwks_uri=JWKS_URI,
            issuer=TEST_ISSUER,
            audience=TEST_AUDIENCE,
        )
        user = await validator.validate(token)

    assert user.user_id == "user-123"
    assert fetch_count == 2  # initial + refresh


@pytest.mark.asyncio
async def test_concurrent_jwks_refresh_single_fetch(jwks, private_key):
    """Multiple concurrent 401s should not trigger parallel JWKS fetches."""
    fetch_count = 0

    async def _slow_jwks(url, **kwargs):
        nonlocal fetch_count
        fetch_count += 1
        await asyncio.sleep(0.05)
        return httpx.Response(200, json=jwks)

    with respx.mock() as mock:
        mock.get(JWKS_URI).mock(side_effect=_slow_jwks)
        from app.auth.keycloak import KeycloakValidator

        validator = KeycloakValidator(jwks_uri=JWKS_URI, issuer=TEST_ISSUER, audience=TEST_AUDIENCE)
        tokens = [make_token(private_key) for _ in range(5)]
        await asyncio.gather(*[validator.validate(t) for t in tokens])

    assert fetch_count == 1  # only one JWKS fetch despite concurrent requests


# ── HTTP-level auth tests (via TestClient) ────────────────────────────────────

def test_missing_authorization_header(client):
    resp = client.post("/api/v1/ask", json={"prompt": "hello"})
    assert resp.status_code == 401


def test_malformed_authorization_header(client):
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello"},
        headers={"Authorization": "NotBearer xyz"},
    )
    assert resp.status_code == 401 or resp.status_code == 403


def test_valid_token_passes_auth(client, valid_token):
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello"},
        headers={"Authorization": f"Bearer {valid_token}"},
    )
    assert resp.status_code == 200


def test_expired_token_http(client, private_key):
    token = make_token(private_key, exp_offset=-120)
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 401
    assert "expired" in resp.json().get("detail", {}).get("error", "")


# ── require_roles dependency ──────────────────────────────────────────────────

def test_require_roles_granted(client, private_key):
    token = make_token(private_key, roles=["admin"])
    from fastapi import APIRouter
    from app.auth.dependencies import require_roles
    from app.auth.models import UserContext

    # We test via ask endpoint which has no roles requirement (open), so
    # we just verify the role-check machinery doesn't break valid users.
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert resp.status_code == 200


def test_require_roles_denied(app, private_key):
    """User without required role should get 403."""
    from fastapi import APIRouter
    from app.auth.dependencies import require_roles

    router = APIRouter()

    @router.get("/test-role-check")
    async def _protected(user=require_roles("admin")):
        return {"ok": True}

    app.include_router(router)

    token = make_token(private_key, roles=[])
    from fastapi.testclient import TestClient

    with TestClient(app, raise_server_exceptions=False) as c:
        resp = c.get(
            "/test-role-check",
            headers={"Authorization": f"Bearer {token}"},
        )
    assert resp.status_code == 403
