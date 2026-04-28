"""Unit tests for app.sql.validator — one test per rejection case."""
from __future__ import annotations

import pytest

from app.sql.errors import (
    ForbiddenFunctionError,
    MissingTenantFilterError,
    MultipleStatementsError,
    NonSelectStatementError,
    SelectStarForbiddenError,
    SqlParseError,
    SqlStatementTooLongError,
    SqlValidationError,
    SystemSchemaAccessError,
    UnauthorizedTableError,
    UnknownParameterError,
    UnqualifiedTableError,
)
from app.sql.schemas import QualifiedTableName
from app.sql.validator import validate_sql

# ── Fixtures ──────────────────────────────────────────────────────────────────

USERS = QualifiedTableName("public", "users")
NOTIFS = QualifiedTableName("public", "notifications")

ALLOWED = {USERS, NOTIFS}
TENANT_SCOPED = {USERS, NOTIFS}
REQUIRED = {"tenant_id"}
MAX_LIMIT = 10000


def _v(sql: str, *, allowed=None, tenant_scoped=None, required=None, max_limit=MAX_LIMIT):
    return validate_sql(
        sql,
        allowed_tables=allowed or ALLOWED,
        required_params=required or REQUIRED,
        tenant_scoped_tables=tenant_scoped or TENANT_SCOPED,
        max_limit=max_limit,
    )


# ── Parse errors ──────────────────────────────────────────────────────────────

def test_parse_error_malformed_sql():
    with pytest.raises(SqlParseError):
        _v("SELECT FROM WHERE")


# ── Non-SELECT statements ─────────────────────────────────────────────────────

@pytest.mark.parametrize("sql", [
    "INSERT INTO public.users (tenant_id, email) VALUES (:tenant_id, 'x@y.com')",
    "UPDATE public.users SET email = 'x' WHERE tenant_id = :tenant_id",
    "DELETE FROM public.users WHERE tenant_id = :tenant_id",
    "DROP TABLE public.users",
    "ALTER TABLE public.users ADD COLUMN foo TEXT",
    "CREATE TABLE public.foo (id INT)",
    "TRUNCATE public.users",
])
def test_non_select_rejected(sql: str):
    with pytest.raises(NonSelectStatementError):
        _v(sql)


# ── Multiple statements ───────────────────────────────────────────────────────

def test_multiple_statements_rejected():
    with pytest.raises(MultipleStatementsError):
        _v(
            "SELECT id FROM public.users WHERE tenant_id = :tenant_id; "
            "SELECT id FROM public.notifications WHERE tenant_id = :tenant_id"
        )


# ── DML via CTE ───────────────────────────────────────────────────────────────

def test_dml_in_cte_rejected():
    sql = (
        "WITH deleted AS (DELETE FROM public.users WHERE tenant_id = :tenant_id RETURNING id) "
        "SELECT id FROM deleted"
    )
    with pytest.raises(NonSelectStatementError):
        _v(sql)


# ── Forbidden functions ───────────────────────────────────────────────────────

@pytest.mark.parametrize("fn", [
    "pg_sleep(10)",
    "pg_read_file('/etc/passwd')",
    "pg_ls_dir('/')",
    "pg_terminate_backend(1234)",
    "pg_cancel_backend(1234)",
])
def test_forbidden_functions_rejected(fn: str):
    sql = f"SELECT {fn} FROM public.users WHERE tenant_id = :tenant_id"
    with pytest.raises((ForbiddenFunctionError, SqlParseError, NonSelectStatementError)):
        _v(sql)


# ── System schemas ────────────────────────────────────────────────────────────

def test_pg_catalog_rejected():
    with pytest.raises(SystemSchemaAccessError):
        _v(
            "SELECT schemaname FROM pg_catalog.pg_tables WHERE tenant_id = :tenant_id",
            allowed={QualifiedTableName("pg_catalog", "pg_tables")},
            tenant_scoped=set(),
        )


def test_information_schema_rejected():
    with pytest.raises(SystemSchemaAccessError):
        _v(
            "SELECT table_name FROM information_schema.tables",
            allowed={QualifiedTableName("information_schema", "tables")},
            tenant_scoped=set(),
            required=set(),
        )


# ── Unqualified table ─────────────────────────────────────────────────────────

def test_unqualified_table_rejected():
    with pytest.raises(UnqualifiedTableError):
        _v("SELECT id FROM users WHERE tenant_id = :tenant_id")


# ── Unauthorized table ────────────────────────────────────────────────────────

def test_unauthorized_table_rejected():
    with pytest.raises(UnauthorizedTableError):
        _v(
            "SELECT id FROM public.secrets WHERE tenant_id = :tenant_id",
            tenant_scoped={QualifiedTableName("public", "secrets")},
        )


# ── Missing tenant filter ─────────────────────────────────────────────────────

def test_missing_tenant_filter_rejected():
    with pytest.raises(MissingTenantFilterError):
        _v("SELECT COUNT(*) FROM public.users")


def test_wrong_param_name_rejected():
    """WHERE tenant_id = :org_id should be rejected (wrong param name)."""
    with pytest.raises((MissingTenantFilterError, UnknownParameterError)):
        _v("SELECT id FROM public.users WHERE u.tenant_id = :org_id")


# ── Unknown parameter ─────────────────────────────────────────────────────────

def test_unknown_parameter_rejected():
    with pytest.raises(UnknownParameterError):
        _v(
            "SELECT id FROM public.users WHERE tenant_id = :tenant_id AND created_at > :date_from"
        )


def test_known_extra_param_accepted():
    result = _v(
        "SELECT id FROM public.users WHERE tenant_id = :tenant_id AND created_at > :date_from",
        required={"tenant_id", "date_from"},
    )
    assert "date_from" in result.parameters_used


# ── SELECT * ─────────────────────────────────────────────────────────────────

def test_select_star_rejected():
    with pytest.raises(SelectStarForbiddenError):
        _v("SELECT * FROM public.users WHERE tenant_id = :tenant_id")


def test_select_star_in_subquery_rejected():
    with pytest.raises(SelectStarForbiddenError):
        _v(
            "SELECT id FROM (SELECT * FROM public.users WHERE tenant_id = :tenant_id) AS sub"
        )


# ── Statement length ──────────────────────────────────────────────────────────

def test_statement_too_long_rejected():
    long_comment = "-- " + "x" * 4000
    sql = f"{long_comment}\nSELECT id FROM public.users WHERE tenant_id = :tenant_id"
    with pytest.raises(SqlStatementTooLongError):
        _v(sql)


# ── Positive tests ────────────────────────────────────────────────────────────

def test_valid_scalar_aggregation_no_limit_needed():
    result = _v(
        "SELECT COUNT(*) AS cnt FROM public.users WHERE tenant_id = :tenant_id"
    )
    assert result.has_aggregation is True
    assert "LIMIT" not in result.sql.upper()
    assert not result.warnings


def test_valid_query_with_limit_passes_through():
    result = _v(
        "SELECT id FROM public.users WHERE tenant_id = :tenant_id LIMIT 100"
    )
    assert "LIMIT 100" in result.sql.upper() or "limit 100" in result.sql.lower()
    assert not result.warnings


def test_limit_too_high_is_clamped():
    result = _v(
        "SELECT id FROM public.users WHERE tenant_id = :tenant_id LIMIT 99999"
    )
    assert result.warnings
    assert str(MAX_LIMIT) in result.sql


def test_no_limit_auto_injected():
    result = _v(
        "SELECT id FROM public.users WHERE tenant_id = :tenant_id"
    )
    assert result.warnings
    assert str(MAX_LIMIT) in result.sql


def test_valid_join_with_tenant_filter_on_join_on():
    result = _v(
        "SELECT u.id, n.id AS notif_id "
        "FROM public.users u "
        "JOIN public.notifications n ON n.user_id = u.id AND n.tenant_id = :tenant_id "
        "WHERE u.tenant_id = :tenant_id "
        "LIMIT 50"
    )
    assert result.tables_referenced
    assert not any("missing_tenant" in w.lower() for w in result.warnings)


def test_valid_multi_agg_no_limit():
    result = _v(
        "SELECT COUNT(*) AS cnt, SUM(total_amount) AS total "
        "FROM public.notifications WHERE tenant_id = :tenant_id",
        allowed={QualifiedTableName("public", "notifications")},
        tenant_scoped={QualifiedTableName("public", "notifications")},
    )
    assert result.has_aggregation is True
    assert "LIMIT" not in result.sql.upper()


def test_tables_referenced_populated():
    result = _v(
        "SELECT u.id FROM public.users u WHERE u.tenant_id = :tenant_id LIMIT 10"
    )
    assert QualifiedTableName("public", "users") in result.tables_referenced


def test_warnings_are_strings():
    result = _v(
        "SELECT id FROM public.users WHERE tenant_id = :tenant_id"
    )
    assert all(isinstance(w, str) for w in result.warnings)


def test_non_tenant_scoped_table_no_filter_needed():
    """Table not in tenant_scoped set should not require tenant filter."""
    result = _v(
        "SELECT id FROM public.users WHERE id = '1234' LIMIT 10",
        tenant_scoped=set(),
    )
    assert result.sql  # passes without MissingTenantFilter
