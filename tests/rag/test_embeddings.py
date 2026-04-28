"""Tests for app.rag.embeddings utility functions (no DB required)."""
from __future__ import annotations

import math
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.rag.embeddings import (
    _validate_text,
    compute_source_hash,
    embed_batch,
    embed_text,
    normalize,
)
from app.rag.errors import EmbeddingInputError, EmbeddingRateLimitError


# ── compute_source_hash ───────────────────────────────────────────────────────


def test_compute_source_hash_deterministic() -> None:
    h1 = compute_source_hash("hello")
    h2 = compute_source_hash("hello")
    assert h1 == h2


def test_compute_source_hash_different_inputs() -> None:
    assert compute_source_hash("a") != compute_source_hash("b")


def test_compute_source_hash_length() -> None:
    # SHA-256 hex digest is always 64 chars
    assert len(compute_source_hash("test")) == 64


# ── normalize ─────────────────────────────────────────────────────────────────


def test_normalize_unit_vector() -> None:
    vec = [3.0, 4.0]
    result = normalize(vec)
    assert abs(result[0] - 0.6) < 1e-9
    assert abs(result[1] - 0.8) < 1e-9


def test_normalize_already_unit() -> None:
    vec = [1.0, 0.0, 0.0]
    result = normalize(vec)
    assert abs(result[0] - 1.0) < 1e-9


def test_normalize_zero_vector_returns_as_is() -> None:
    vec = [0.0, 0.0, 0.0]
    result = normalize(vec)
    assert result == [0.0, 0.0, 0.0]


def test_normalize_result_is_unit_length() -> None:
    import random

    vec = [random.random() for _ in range(100)]
    result = normalize(vec)
    magnitude = math.sqrt(sum(x * x for x in result))
    assert abs(magnitude - 1.0) < 1e-9


# ── _validate_text ────────────────────────────────────────────────────────────


def test_validate_text_valid() -> None:
    _validate_text("Hello world")  # should not raise


def test_validate_text_empty_raises() -> None:
    with pytest.raises(EmbeddingInputError, match="empty"):
        _validate_text("")


def test_validate_text_whitespace_only_raises() -> None:
    with pytest.raises(EmbeddingInputError, match="empty"):
        _validate_text("   ")


def test_validate_text_too_long_raises() -> None:
    long_text = "x" * (8000 * 4 + 1)
    with pytest.raises(EmbeddingInputError, match="too long"):
        _validate_text(long_text)


# ── embed_text ────────────────────────────────────────────────────────────────


@pytest.fixture
def fake_aoai_client() -> AsyncMock:
    raw_vec = [1.0] + [0.0] * 1535
    embedding_obj = MagicMock()
    embedding_obj.index = 0
    embedding_obj.embedding = raw_vec
    response = MagicMock()
    response.data = [embedding_obj]
    client = AsyncMock()
    client.embeddings.create = AsyncMock(return_value=response)
    return client


@pytest.fixture
def fake_settings() -> MagicMock:
    s = MagicMock()
    s.azure_openai_embedding_deployment = "test-embed"
    s.azure_openai_embedding_dimension = 1536
    return s


async def test_embed_text_returns_normalized_vector(
    fake_aoai_client: AsyncMock, fake_settings: MagicMock
) -> None:
    result = await embed_text(fake_aoai_client, "some text", fake_settings)
    assert len(result) == 1536
    magnitude = math.sqrt(sum(x * x for x in result))
    assert abs(magnitude - 1.0) < 1e-9


async def test_embed_text_empty_raises(
    fake_aoai_client: AsyncMock, fake_settings: MagicMock
) -> None:
    with pytest.raises(EmbeddingInputError):
        await embed_text(fake_aoai_client, "", fake_settings)


async def test_embed_text_rate_limit_wraps_error(
    fake_aoai_client: AsyncMock, fake_settings: MagicMock
) -> None:
    from openai import RateLimitError

    fake_response = MagicMock()
    fake_response.status_code = 429
    fake_response.headers = {}
    fake_response.json.return_value = {"error": {"message": "rate limited"}}

    fake_aoai_client.embeddings.create.side_effect = RateLimitError(
        "rate limited",
        response=fake_response,
        body={"error": {"message": "rate limited"}},
    )
    with pytest.raises(EmbeddingRateLimitError):
        await embed_text(fake_aoai_client, "text", fake_settings)


# ── embed_batch ───────────────────────────────────────────────────────────────


async def test_embed_batch_empty_returns_empty(
    fake_aoai_client: AsyncMock, fake_settings: MagicMock
) -> None:
    result = await embed_batch(fake_aoai_client, [], fake_settings)
    assert result == []


async def test_embed_batch_single(
    fake_aoai_client: AsyncMock, fake_settings: MagicMock
) -> None:
    result = await embed_batch(fake_aoai_client, ["hello"], fake_settings)
    assert len(result) == 1
    assert len(result[0]) == 1536


async def test_embed_batch_chunked(
    fake_aoai_client: AsyncMock, fake_settings: MagicMock
) -> None:
    texts = [f"text {i}" for i in range(300)]

    def make_response(texts_batch: list[str]) -> MagicMock:
        data = []
        for i, _ in enumerate(texts_batch):
            obj = MagicMock()
            obj.index = i
            obj.embedding = [1.0] + [0.0] * 1535
            data.append(obj)
        resp = MagicMock()
        resp.data = data
        return resp

    call_count = 0

    async def side_effect(**kwargs: object) -> MagicMock:
        nonlocal call_count
        call_count += 1
        inp = kwargs.get("input", [])
        return make_response(inp)  # type: ignore[arg-type]

    fake_aoai_client.embeddings.create = side_effect
    result = await embed_batch(fake_aoai_client, texts, fake_settings)
    assert len(result) == 300
    # 300 texts / 256 per batch = 2 calls
    assert call_count == 2
