from __future__ import annotations


class RagError(Exception):
    """Base class for RAG subsystem errors."""

    reason: str = "rag_error"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.reason
        super().__init__(self.detail)


class MetadataDBError(RagError):
    """Metadata database operation failed."""

    reason = "metadata_db_error"


class EmbeddingError(RagError):
    """Embedding call to Azure OpenAI failed."""

    reason = "embedding_error"


class EmbeddingRateLimitError(EmbeddingError):
    """Embedding call hit rate limits."""

    reason = "embedding_rate_limited"


class EmbeddingInputError(RagError):
    """Embedding input is invalid (empty, too long, etc.)."""

    reason = "embedding_input_invalid"


class MetadataValidationError(RagError):
    """YAML metadata failed schema validation."""

    reason = "metadata_validation_error"

    def __init__(self, detail: str, path: str | None = None) -> None:
        super().__init__(detail)
        self.path = path


class SeedError(RagError):
    """Seed operation failed."""

    reason = "seed_error"
