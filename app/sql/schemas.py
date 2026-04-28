from __future__ import annotations

from typing import Any, Literal, NamedTuple

from pydantic import BaseModel


class QualifiedTableName(NamedTuple):
    schema: str
    table: str

    def __str__(self) -> str:
        return f"{self.schema}.{self.table}"


class ValidatedSql(BaseModel):
    sql: str
    tables_referenced: list[QualifiedTableName]
    parameters_used: list[str]
    has_aggregation: bool
    warnings: list[str] = []


class ExecutedColumn(BaseModel):
    name: str
    type: Literal["string", "number", "integer", "boolean", "datetime", "date", "null", "other"]


class ExecutionResult(BaseModel):
    columns: list[ExecutedColumn]
    rows: list[dict[str, Any]]
    row_count: int
    truncated: bool
    execution_ms: int
    sql_executed: str
