"""Shared fixtures for the entire test suite."""
from __future__ import annotations

import os
from typing import Any, AsyncIterator, Generator

import httpx
import pytest
import pytest_asyncio
import respx
from fastapi.testclient import TestClient
from httpx import AsyncClient

from tests.fixtures.keys import (
    TEST_AUDIENCE,
    TEST_ISSUER,
    TEST_KID,
    _JWKS,
    _PRIVATE_KEY,
    _PUBLIC_KEY,
    make_token,
)

JWKS_URI = f"{TEST_ISSUER}/.well-known/jwks.json"


# ── Key material fixtures ─────────────────────────────────────────────────────

@pytest.fixture(scope="session")
def private_key():
    return _PRIVATE_KEY


@pytest.fixture(scope="session")
def public_key():
    return _PUBLIC_KEY


@pytest.fixture(scope="session")
def jwks() -> dict[str, Any]:
    return _JWKS


@pytest.fixture
def valid_token() -> str:
    return make_token(_PRIVATE_KEY, kid=TEST_KID, issuer=TEST_ISSUER, audience=TEST_AUDIENCE)


# ── App + HTTP client ─────────────────────────────────────────────────────────

@pytest.fixture
def mock_jwks_response():
    """Patch httpx so JWKS fetch returns our test keys without network."""
    with respx.mock(assert_all_called=False) as mock:
        mock.get(JWKS_URI).mock(return_value=httpx.Response(200, json=_JWKS))
        yield mock


@pytest.fixture
def app(mock_jwks_response):
    """Return a FastAPI app wired with test settings, startup complete."""
    os.environ.update(
        {
            "ANALYTICS_AI_ENVIRONMENT": "local",
            "ANALYTICS_AI_KEYCLOAK_JWKS_URI": JWKS_URI,
            "ANALYTICS_AI_KEYCLOAK_ISSUER": TEST_ISSUER,
            "ANALYTICS_AI_KEYCLOAK_AUDIENCE": TEST_AUDIENCE,
        }
    )

    from app.config import get_settings
    from app.auth.keycloak import KeycloakValidator
    from app.main import create_app
    from app.logging_config import configure_logging

    get_settings.cache_clear()
    settings = get_settings()
    configure_logging(settings)

    _app = create_app(settings)

    # Set up state manually to skip full lifespan in sync tests
    _app.state.startup_complete = True
    _app.state.aoai_client = None

    validator = KeycloakValidator(
        jwks_uri=JWKS_URI,
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        clock_skew_seconds=30,
    )
    _app.state.keycloak_validator = validator

    return _app


@pytest.fixture
def client(app) -> Generator[TestClient, None, None]:
    with TestClient(app, raise_server_exceptions=False) as c:
        yield c


@pytest_asyncio.fixture
async def async_client(app) -> AsyncIterator[AsyncClient]:
    from httpx import ASGITransport
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as c:
        yield c
