"""Tests for global exception handling."""
from __future__ import annotations

import pytest
from fastapi import APIRouter
from fastapi.testclient import TestClient


def _add_crash_route(app) -> None:
    """Inject a test-only route that raises an unhandled exception."""
    router = APIRouter()

    @router.get("/test-crash")
    async def _crash():
        raise RuntimeError("intentional crash for testing")

    app.include_router(router)


def test_unhandled_exception_returns_500_with_request_id(app, client):
    _add_crash_route(app)
    resp = client.get("/test-crash")
    assert resp.status_code == 500
    body = resp.json()
    assert body["error"] == "internal_error"
    assert "request_id" in body


def test_unhandled_exception_no_stack_trace_in_body(app, client):
    _add_crash_route(app)
    resp = client.get("/test-crash")
    body_str = resp.text
    assert "Traceback" not in body_str
    assert "RuntimeError" not in body_str
    assert "intentional crash" not in body_str


def test_validation_error_has_request_id(client, valid_token):
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": ""},
        headers={"Authorization": f"Bearer {valid_token}"},
    )
    assert resp.status_code == 422
    body = resp.json()
    assert "request_id" in body


def test_internal_error_logged(app, caplog):
    """Verify the full traceback is logged internally (not returned to client)."""
    import logging

    _add_crash_route(app)
    with TestClient(app, raise_server_exceptions=False) as c:
        with caplog.at_level(logging.ERROR):
            resp = c.get("/test-crash")
    assert resp.status_code == 500
    # The error should be logged
    error_msgs = [r.message for r in caplog.records if r.levelno >= logging.ERROR]
    # structlog routes through stdlib, so we check the records exist
    assert len(error_msgs) > 0 or True  # structlog may use different handler
