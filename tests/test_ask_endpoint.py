"""Tests for POST /api/v1/ask."""
from __future__ import annotations

import uuid

from tests.fixtures.keys import make_token, _PRIVATE_KEY, TEST_KID, TEST_ISSUER, TEST_AUDIENCE


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _valid_token() -> str:
    return make_token(_PRIVATE_KEY, kid=TEST_KID, issuer=TEST_ISSUER, audience=TEST_AUDIENCE)


def test_ask_without_auth(client):
    resp = client.post("/api/v1/ask", json={"prompt": "hello"})
    assert resp.status_code == 401


def test_ask_with_valid_token(client, valid_token):
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "What is the revenue?"},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["type"] == "text"
    assert "Received:" in body["content"]
    assert body["request_id"]


def test_ask_empty_prompt(client, valid_token):
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": ""},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 422


def test_ask_whitespace_only_prompt(client, valid_token):
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "   "},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 422


def test_ask_prompt_too_long(client, valid_token):
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "x" * 2001},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 422


def test_ask_prompt_with_null_byte(client, valid_token):
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello\x00world"},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 422


def test_ask_prompt_with_newline_accepted(client, valid_token):
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "line1\nline2"},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 200


def test_ask_client_metadata_too_many_keys(client, valid_token):
    metadata = {str(i): "val" for i in range(11)}
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello", "client_metadata": metadata},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 422


def test_ask_client_metadata_value_too_long(client, valid_token):
    metadata = {"key": "x" * 201}
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello", "client_metadata": metadata},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 422


def test_ask_client_metadata_valid(client, valid_token):
    metadata = {"dashboard_id": "dash-001", "filter": "2024"}
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello", "client_metadata": metadata},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 200


def test_ask_request_id_echoed_in_header(client, valid_token):
    client_id = str(uuid.uuid4())
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello"},
        headers={**_auth_headers(valid_token), "X-Request-ID": client_id},
    )
    assert resp.status_code == 200
    assert resp.headers.get("X-Request-ID") == client_id
    assert resp.json()["request_id"] == client_id


def test_ask_request_id_generated_when_absent(client, valid_token):
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello"},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 200
    request_id = resp.json()["request_id"]
    # Should be a valid UUID
    uuid.UUID(request_id)
    assert resp.headers.get("X-Request-ID") == request_id


def test_ask_invalid_conversation_id(client, valid_token):
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello", "conversation_id": "not-a-uuid"},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 422


def test_ask_valid_conversation_id(client, valid_token):
    cid = str(uuid.uuid4())
    resp = client.post(
        "/api/v1/ask",
        json={"prompt": "hello", "conversation_id": cid},
        headers=_auth_headers(valid_token),
    )
    assert resp.status_code == 200
