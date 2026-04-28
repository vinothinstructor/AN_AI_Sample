from __future__ import annotations

import asyncio
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from freezegun import freeze_time


def test_liveness(client):
    resp = client.get("/health/live")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_liveness_alias(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_startup_probe_after_complete(client, app):
    app.state.startup_complete = True
    resp = client.get("/health/startup")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_startup_probe_before_complete(client, app):
    app.state.startup_complete = False
    resp = client.get("/health/startup")
    assert resp.status_code == 503
    app.state.startup_complete = True


def _make_check_ok(latency: int = 10) -> dict[str, Any]:
    return {"status": "ok", "latency_ms": latency}


def _make_check_fail(latency: int = -1) -> dict[str, Any]:
    return {"status": "fail", "latency_ms": latency}


@pytest.mark.asyncio
async def test_readiness_both_ok(async_client, app):
    from app.api.v1 import health as h

    h._readiness_cache.clear()
    with (
        patch("app.api.v1.health._check_keycloak_jwks", AsyncMock(return_value=_make_check_ok())),
        patch("app.api.v1.health._check_azure_openai", AsyncMock(return_value=_make_check_ok())),
    ):
        resp = await async_client.get("/health/ready")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["checks"]["keycloak_jwks"]["status"] == "ok"
    assert body["checks"]["azure_openai"]["status"] == "ok"


@pytest.mark.asyncio
async def test_readiness_one_down_degraded(async_client):
    from app.api.v1 import health as h

    h._readiness_cache.clear()
    with (
        patch("app.api.v1.health._check_keycloak_jwks", AsyncMock(return_value=_make_check_ok())),
        patch(
            "app.api.v1.health._check_azure_openai", AsyncMock(return_value=_make_check_fail())
        ),
    ):
        resp = await async_client.get("/health/ready")
    assert resp.status_code == 200
    assert resp.json()["status"] == "degraded"


@pytest.mark.asyncio
async def test_readiness_both_down_503(async_client):
    from app.api.v1 import health as h

    h._readiness_cache.clear()
    with (
        patch(
            "app.api.v1.health._check_keycloak_jwks", AsyncMock(return_value=_make_check_fail())
        ),
        patch(
            "app.api.v1.health._check_azure_openai", AsyncMock(return_value=_make_check_fail())
        ),
    ):
        resp = await async_client.get("/health/ready")
    assert resp.status_code == 503
    assert resp.json()["status"] == "fail"


@pytest.mark.asyncio
async def test_readiness_cached(async_client):
    """Second call within TTL should not re-invoke checks."""
    from app.api.v1 import health as h

    h._readiness_cache.clear()
    call_count = 0

    async def _counting_ok(*args, **kwargs) -> dict[str, Any]:
        nonlocal call_count
        call_count += 1
        return _make_check_ok()

    with (
        patch("app.api.v1.health._check_keycloak_jwks", side_effect=_counting_ok),
        patch("app.api.v1.health._check_azure_openai", side_effect=_counting_ok),
    ):
        await async_client.get("/health/ready")
        await async_client.get("/health/ready")

    # Each check called once despite two requests
    assert call_count == 2  # 1 per check type on first call


@pytest.mark.asyncio
async def test_readiness_cache_expires(async_client):
    """After TTL the cache should be bypassed and checks re-run."""
    import time
    from app.api.v1 import health as h

    h._readiness_cache.clear()
    call_count = 0

    async def _counting_ok(*args, **kwargs) -> dict[str, Any]:
        nonlocal call_count
        call_count += 1
        return _make_check_ok()

    with (
        patch("app.api.v1.health._check_keycloak_jwks", side_effect=_counting_ok),
        patch("app.api.v1.health._check_azure_openai", side_effect=_counting_ok),
    ):
        await async_client.get("/health/ready")
        first_count = call_count

        # Manually expire the cache
        h._readiness_cache["at"] = time.monotonic() - 20

        await async_client.get("/health/ready")

    assert call_count > first_count  # checks were re-run


def test_readiness_response_has_version(client):
    from app.api.v1 import health as h

    h._readiness_cache.clear()
    with (
        patch("app.api.v1.health._check_keycloak_jwks", AsyncMock(return_value=_make_check_ok())),
        patch("app.api.v1.health._check_azure_openai", AsyncMock(return_value=_make_check_ok())),
    ):
        resp = client.get("/health/ready")
    body = resp.json()
    assert "version" in body
    assert "environment" in body
