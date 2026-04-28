from __future__ import annotations

import hashlib
import math

import structlog
from openai import AsyncAzureOpenAI
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from app.config import Settings
from app.llm.embeddings import create_embeddings
from app.rag.errors import EmbeddingError, EmbeddingInputError, EmbeddingRateLimitError

try:
    from openai import RateLimitError as _OAIRateLimit
    from openai import APIError as _OAIAPIError
except ImportError:  # pragma: no cover
    _OAIRateLimit = Exception  # type: ignore[assignment,misc]
    _OAIAPIError = Exception  # type: ignore[assignment,misc]

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

_MAX_BATCH = 256  # Azure OpenAI hard cap per request
_MAX_TOKENS_APPROX = 8000  # text-embedding-3-small context window (tokens ≈ chars/4)


def compute_source_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def _validate_text(text: str) -> None:
    if not text or not text.strip():
        raise EmbeddingInputError("Embedding input is empty")
    if len(text) / 4 > _MAX_TOKENS_APPROX:
        raise EmbeddingInputError(
            f"Embedding input too long (~{len(text) // 4} tokens, max {_MAX_TOKENS_APPROX})"
        )


def normalize(vec: list[float]) -> list[float]:
    """L2-normalize a vector in place (returns same list)."""
    magnitude = math.sqrt(sum(x * x for x in vec))
    if magnitude == 0:
        return vec
    return [x / magnitude for x in vec]


def _wrap_openai_error(exc: Exception) -> EmbeddingError:
    if isinstance(exc, _OAIRateLimit):
        return EmbeddingRateLimitError(str(exc))
    return EmbeddingError(str(exc))


@retry(
    retry=retry_if_exception_type(_OAIAPIError),
    wait=wait_exponential(multiplier=1, min=2, max=30),
    stop=stop_after_attempt(4),
    reraise=False,
    retry_error_callback=lambda state: (_ for _ in ()).throw(  # type: ignore[misc]
        _wrap_openai_error(state.outcome.exception())  # type: ignore[union-attr]
    ),
)
async def embed_text(
    client: AsyncAzureOpenAI,
    text: str,
    settings: Settings,
) -> list[float]:
    _validate_text(text)
    try:
        vecs = await create_embeddings(client, [text], settings)
    except (_OAIRateLimit, _OAIAPIError):
        raise
    except Exception as exc:
        raise EmbeddingError(str(exc)) from exc
    return normalize(vecs[0])


async def embed_batch(
    client: AsyncAzureOpenAI,
    texts: list[str],
    settings: Settings,
) -> list[list[float]]:
    """Embed a batch of texts, splitting into ≤256-item chunks automatically."""
    if not texts:
        return []

    for text in texts:
        _validate_text(text)

    results: list[list[float]] = []
    for i in range(0, len(texts), _MAX_BATCH):
        chunk = texts[i : i + _MAX_BATCH]
        try:
            vecs = await create_embeddings(client, chunk, settings)
        except (_OAIRateLimit, _OAIAPIError) as exc:
            raise _wrap_openai_error(exc) from exc
        except Exception as exc:
            raise EmbeddingError(str(exc)) from exc
        results.extend(normalize(v) for v in vecs)
        logger.debug(
            "embed_batch_chunk_done",
            chunk_start=i,
            chunk_size=len(chunk),
            total=len(texts),
        )

    return results
