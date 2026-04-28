from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

_CONTROL_CHAR_RE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")  # allow \t(\x09) and \n(\x0a)


class AskRequest(BaseModel):
    prompt: str = Field(min_length=1, max_length=2000)
    conversation_id: str | None = Field(default=None)
    client_metadata: dict[str, str] | None = Field(default=None)

    @field_validator("prompt", mode="before")
    @classmethod
    def _strip_and_validate_prompt(cls, v: Any) -> str:
        if not isinstance(v, str):
            raise ValueError("prompt must be a string")
        stripped: str = v.strip()
        if not stripped:
            raise ValueError("prompt must not be empty after stripping whitespace")
        if _CONTROL_CHAR_RE.search(stripped):
            raise ValueError("prompt contains disallowed control characters")
        return stripped

    @field_validator("conversation_id", mode="before")
    @classmethod
    def _validate_conversation_id(cls, v: Any) -> str | None:
        if v is None:
            return None
        import uuid

        try:
            uuid.UUID(str(v))
        except ValueError as exc:
            raise ValueError("conversation_id must be a valid UUID") from exc
        return str(v)

    @field_validator("client_metadata", mode="before")
    @classmethod
    def _validate_client_metadata(cls, v: Any) -> dict[str, str] | None:
        if v is None:
            return None
        if not isinstance(v, dict):
            raise ValueError("client_metadata must be a dict")
        if len(v) > 10:
            raise ValueError("client_metadata may have at most 10 keys")
        for key, val in v.items():
            if not isinstance(key, str) or not isinstance(val, str):
                raise ValueError("client_metadata keys and values must be strings")
            if len(val) > 200:
                raise ValueError(f"client_metadata value for {key!r} exceeds 200 characters")
        return v


class TokenUsage(BaseModel):
    prompt: int
    completion: int
    total: int


class PipelineTimings(BaseModel):
    retrieval_ms: int
    prompt_build_ms: int | None = None
    llm_ms: int | None = None
    validation_ms: int | None = None
    execution_ms: int | None = None
    llm_chart_ms: int | None = None
    chart_build_ms: int | None = None
    total_ms: int


class AskResponse(BaseModel):
    type: Literal["data", "text", "clarification", "error"]
    data: Any | None = None                    # ExecutionResult when type="data"
    content: str | None = None                 # clarification question or error message
    chart_spec: dict[str, Any] | None = None
    chart_type: str | None = None
    summary: str | None = None
    notes: list[str] = []
    sql: str | None = None
    assumptions: list[str] = []
    request_id: str
    model_used: str | None = None
    tokens_consumed: TokenUsage | None = None
    timings: PipelineTimings | None = None


class ErrorResponse(BaseModel):
    error: str
    message: str | None = None
    code: str | None = None
    request_id: str
