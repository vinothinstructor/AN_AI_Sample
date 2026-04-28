from __future__ import annotations

import hashlib
import time
from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

import structlog
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from app.sql.errors import (
    ExecutionParameterError,
    SqlExecutionError,
    SqlTimeoutError,
    WarehouseConnectionError,
)
from app.sql.schemas import ExecutedColumn, ExecutionResult, ValidatedSql

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

# ── Postgres type → JSON-friendly bucket ─────────────────────────────────────

_PG_TYPE_MAP: dict[str, str] = {
    # integers
    "int2": "integer",
    "int4": "integer",
    "int8": "integer",
    "integer": "integer",
    "bigint": "integer",
    "smallint": "integer",
    "serial": "integer",
    "bigserial": "integer",
    # numbers
    "float4": "number",
    "float8": "number",
    "real": "number",
    "double precision": "number",
    "numeric": "number",
    "decimal": "number",
    # text
    "text": "string",
    "varchar": "string",
    "character varying": "string",
    "char": "string",
    "bpchar": "string",
    "name": "string",
    "uuid": "string",
    "citext": "string",
    "json": "string",
    "jsonb": "string",
    # boolean
    "bool": "boolean",
    "boolean": "boolean",
    # datetime
    "timestamp": "datetime",
    "timestamptz": "datetime",
    "timestamp without time zone": "datetime",
    "timestamp with time zone": "datetime",
    # date
    "date": "date",
    # null
    "void": "null",
}


def _pg_type_to_json(pg_type: str) -> str:
    return _PG_TYPE_MAP.get(pg_type.lower(), "other")


def _python_type_to_json(pg_type: str, value: Any) -> str:
    """Infer JSON type from actual Python value when PG type is unknown."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, Decimal):
        return "number"
    if isinstance(value, datetime):
        return "datetime"
    if isinstance(value, date):
        return "date"
    return _pg_type_to_json(pg_type)


def _serialize_value(value: Any) -> Any:
    """Convert Python DB values to JSON-safe primitives."""
    if value is None:
        return None
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, UUID):
        return str(value)
    if isinstance(value, bytes):
        raise SqlExecutionError(
            "Binary column values are not supported in query results."
        )
    return value


def _sql_hash(sql: str) -> str:
    return hashlib.sha256(sql.encode()).hexdigest()[:16]


async def execute_query(
    session: AsyncSession,
    validated: ValidatedSql,
    params: dict[str, Any],
    *,
    timeout_ms: int,
    row_cap: int,
) -> ExecutionResult:
    """
    Execute a validated, parameterized SQL query against the warehouse.

    - Sets per-statement timeout via SET LOCAL.
    - Always rolls back (read-only discipline).
    - Caps result rows at row_cap; sets truncated=True if exceeded.
    - Never commits. Never passes raw SQL errors to callers.
    """
    sql = validated.sql
    sql_h = _sql_hash(sql)

    # ── Parameter validation ──────────────────────────────────────────────────
    sql_params = set(validated.parameters_used)
    provided = set(params.keys())

    missing = sql_params - provided
    if missing:
        raise ExecutionParameterError(
            f"Missing execution parameters: {sorted(missing)}"
        )

    extra = provided - sql_params
    if extra:
        raise ExecutionParameterError(
            f"Extra execution parameters not present in SQL: {sorted(extra)}"
        )

    tenant_id = params.get("tenant_id")
    if "tenant_id" in sql_params:
        if not tenant_id or not str(tenant_id).strip():
            raise ExecutionParameterError("tenant_id parameter must be a non-empty string.")

    # ── Execute ───────────────────────────────────────────────────────────────
    start = time.perf_counter()

    try:
        async with session.begin():
            # Per-statement timeout (read-only discipline: always rolls back)
            await session.execute(text(f"SET LOCAL statement_timeout = '{timeout_ms}'"))

            bound = text(sql).bindparams(**params)
            raw_result = await session.execute(bound)

            # Collect cursor description
            cursor_keys: list[str] = list(raw_result.keys())
            cursor_types: list[str] = []
            if hasattr(raw_result, "cursor") and hasattr(raw_result.cursor, "description"):
                cursor_types = [
                    (col.type_code.__name__ if hasattr(col, "type_code") and col.type_code else "")
                    for col in (raw_result.cursor.description or [])
                ]
            else:
                cursor_types = [""] * len(cursor_keys)

            # Fetch up to row_cap + 1 to detect truncation
            raw_rows = raw_result.mappings().fetchmany(row_cap + 1)

            truncated = len(raw_rows) > row_cap
            rows_to_return = list(raw_rows[:row_cap])

            execution_ms = int((time.perf_counter() - start) * 1000)

            # Serialize rows
            serialized_rows: list[dict[str, Any]] = []
            for row in rows_to_return:
                serialized_rows.append({k: _serialize_value(v) for k, v in row.items()})

            # Build column metadata
            columns: list[ExecutedColumn] = []
            for i, col_name in enumerate(cursor_keys):
                pg_type = cursor_types[i] if i < len(cursor_types) else ""
                # Infer type from first non-null value if pg_type unknown
                if not pg_type and serialized_rows:
                    sample = next(
                        (r[col_name] for r in serialized_rows if r.get(col_name) is not None),
                        None,
                    )
                    inferred = _python_type_to_json("", sample)
                else:
                    inferred = _pg_type_to_json(pg_type)
                columns.append(ExecutedColumn(name=col_name, type=inferred))  # type: ignore[arg-type]

            logger.info(
                "warehouse_db.query_completed",
                sql_hash=sql_h,
                row_count=len(serialized_rows),
                truncated=truncated,
                duration_ms=execution_ms,
            )

            # Always rollback — we're read-only
            raise _RollbackSentinel()

    except _RollbackSentinel:
        pass
    except OperationalError as exc:
        execution_ms = int((time.perf_counter() - start) * 1000)
        err_str = str(exc).lower()
        pg_code = _extract_pg_code(exc)
        if "statement timeout" in err_str or pg_code == "57014":
            logger.warning("sql.execution_timeout", sql_hash=sql_h, duration_ms=execution_ms)
            raise SqlTimeoutError(
                "Query exceeded the statement timeout.", pg_code=pg_code
            ) from exc
        if "connection" in err_str or "could not connect" in err_str:
            logger.warning("sql.connection_error", sql_hash=sql_h, error=err_str[:200])
            raise WarehouseConnectionError(
                "Could not connect to the warehouse database.", pg_code=pg_code
            ) from exc
        logger.warning("sql.execution_error", sql_hash=sql_h, pg_code=pg_code, error=err_str[:200])
        raise SqlExecutionError(
            "Warehouse query failed.", pg_code=pg_code
        ) from exc
    except ProgrammingError as exc:
        execution_ms = int((time.perf_counter() - start) * 1000)
        pg_code = _extract_pg_code(exc)
        logger.warning("sql.execution_error", sql_hash=sql_h, pg_code=pg_code)
        raise SqlExecutionError("Warehouse query failed.", pg_code=pg_code) from exc
    except SqlExecutionError:
        raise
    except Exception as exc:
        execution_ms = int((time.perf_counter() - start) * 1000)
        logger.warning("sql.unexpected_error", sql_hash=sql_h, error=type(exc).__name__)
        raise SqlExecutionError("Unexpected error executing warehouse query.") from exc

    return ExecutionResult(
        columns=columns,
        rows=serialized_rows,
        row_count=len(serialized_rows),
        truncated=truncated,
        execution_ms=execution_ms,
        sql_executed=sql,
    )


class _RollbackSentinel(Exception):
    """Internal sentinel used to trigger transaction rollback after read."""


def _extract_pg_code(exc: Exception) -> str | None:
    """Extract Postgres error code from SQLAlchemy exception if available."""
    orig = getattr(exc, "orig", None)
    if orig is None:
        return None
    return getattr(orig, "pgcode", None)
