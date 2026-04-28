from __future__ import annotations

from pydantic import BaseModel, ConfigDict, model_validator


class SqlGenerationResponse(BaseModel):
    """Structured response expected from the LLM SQL-generation call."""

    model_config = ConfigDict(extra="forbid")

    sql: str | None = None
    needs_clarification: bool = False
    clarification_question: str | None = None
    is_out_of_scope: bool = False
    assumptions: list[str] = []

    @model_validator(mode="after")
    def _check_consistency(self) -> SqlGenerationResponse:
        has_sql = bool(self.sql and self.sql.strip())
        needs_clari = self.needs_clarification
        out_of_scope = self.is_out_of_scope

        # Exactly one outcome must be set
        outcomes = sum([has_sql, needs_clari, out_of_scope])
        if outcomes == 0:
            raise ValueError(
                "Response must include exactly one of: sql, needs_clarification=true, "
                "or is_out_of_scope=true."
            )
        if outcomes > 1:
            raise ValueError(
                "Only one of sql, needs_clarification, or is_out_of_scope may be set."
            )

        if needs_clari and not self.clarification_question:
            raise ValueError("clarification_question must be set when needs_clarification=true.")

        return self


class LlmSqlGeneration(BaseModel):
    """Full result from a generate_sql call including usage metadata."""

    sql_generation: SqlGenerationResponse
    model: str
    tokens_in: int
    tokens_out: int
    latency_ms: int
    finish_reason: str
