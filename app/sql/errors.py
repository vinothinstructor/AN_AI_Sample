from __future__ import annotations


class SqlError(Exception):
    """Base class for all SQL-layer errors."""

    code: str = "sql_error"

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


# ── Validation errors ─────────────────────────────────────────────────────────


class SqlValidationError(SqlError):
    """SQL failed static validation — do not execute."""

    code = "sql_validation_error"


class SqlParseError(SqlValidationError):
    code = "sql_parse_error"


class MultipleStatementsError(SqlValidationError):
    code = "multiple_statements"


class NonSelectStatementError(SqlValidationError):
    code = "non_select"


class ForbiddenFunctionError(SqlValidationError):
    code = "forbidden_function"

    def __init__(self, func_name: str) -> None:
        super().__init__(f"Forbidden function: {func_name!r}")
        self.func_name = func_name


class SystemSchemaAccessError(SqlValidationError):
    code = "system_schema_access"


class UnqualifiedTableError(SqlValidationError):
    code = "unqualified_table"


class UnauthorizedTableError(SqlValidationError):
    code = "unauthorized_table"


class MissingTenantFilterError(SqlValidationError):
    code = "missing_tenant_filter"


class UnknownParameterError(SqlValidationError):
    code = "unknown_parameter"


class SelectStarForbiddenError(SqlValidationError):
    code = "select_star_forbidden"


class SqlStatementTooLongError(SqlValidationError):
    code = "statement_too_long"


# ── Execution errors ──────────────────────────────────────────────────────────


class SqlExecutionError(SqlError):
    """Execution against the warehouse DB failed."""

    code = "sql_execution_error"

    def __init__(self, message: str, pg_code: str | None = None) -> None:
        super().__init__(message)
        self.pg_code = pg_code


class SqlTimeoutError(SqlExecutionError):
    code = "sql_timeout"


class WarehouseConnectionError(SqlExecutionError):
    code = "warehouse_connection_error"


class ExecutionParameterError(SqlExecutionError):
    code = "execution_parameter_error"
