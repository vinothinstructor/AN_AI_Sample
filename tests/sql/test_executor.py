"""Tests for app.sql.executor against a real Postgres warehouse container."""
from __future__ import annotations

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.sql.errors import ExecutionParameterError, SqlTimeoutError
from app.sql.executor import execute_query
from app.sql.schemas import QualifiedTableName, ValidatedSql

from tests.sql.conftest import TENANT_A, TENANT_B

ORDERS_TABLE = QualifiedTableName("public", "orders")


def _make_validated(sql: str, params: list[str] | None = None) -> ValidatedSql:
    return ValidatedSql(
        sql=sql,
        tables_referenced=[ORDERS_TABLE],
        parameters_used=params or ["tenant_id"],
        has_aggregation=False,
        warnings=[],
    )


@pytest.mark.usefixtures("seed_warehouse")
class TestExecuteQuery:
    async def test_happy_path(self, warehouse_session: AsyncSession) -> None:
        validated = _make_validated(
            "SELECT id, status, total_amount FROM public.orders "
            "WHERE tenant_id = :tenant_id ORDER BY created_at"
        )
        result = await execute_query(
            warehouse_session,
            validated,
            {"tenant_id": TENANT_A},
            timeout_ms=5000,
            row_cap=100,
        )
        assert result.row_count == 3
        assert all(r["status"] in ("completed", "pending") for r in result.rows)
        assert not result.truncated

    async def test_tenant_isolation(self, warehouse_session: AsyncSession) -> None:
        validated = _make_validated(
            "SELECT id FROM public.orders WHERE tenant_id = :tenant_id"
        )
        result_a = await execute_query(
            warehouse_session, validated, {"tenant_id": TENANT_A},
            timeout_ms=5000, row_cap=100,
        )
        result_b = await execute_query(
            warehouse_session, validated, {"tenant_id": TENANT_B},
            timeout_ms=5000, row_cap=100,
        )
        ids_a = {r["id"] for r in result_a.rows}
        ids_b = {r["id"] for r in result_b.rows}
        assert ids_a.isdisjoint(ids_b), "Tenant rows must be isolated"

    async def test_row_cap_truncation(self, warehouse_session: AsyncSession) -> None:
        validated = _make_validated(
            "SELECT id FROM public.orders WHERE tenant_id = :tenant_id"
        )
        result = await execute_query(
            warehouse_session, validated, {"tenant_id": TENANT_A},
            timeout_ms=5000, row_cap=1,
        )
        assert result.truncated is True
        assert result.row_count == 1

    async def test_timeout_raises(self, warehouse_session: AsyncSession) -> None:
        validated = ValidatedSql(
            sql="SELECT pg_sleep(10), id FROM public.orders WHERE tenant_id = :tenant_id LIMIT 1",
            tables_referenced=[ORDERS_TABLE],
            parameters_used=["tenant_id"],
            has_aggregation=False,
            warnings=[],
        )
        with pytest.raises(SqlTimeoutError):
            await execute_query(
                warehouse_session, validated, {"tenant_id": TENANT_A},
                timeout_ms=200, row_cap=10,
            )

    async def test_parameter_mismatch_raises(self, warehouse_session: AsyncSession) -> None:
        validated = _make_validated(
            "SELECT id FROM public.orders WHERE tenant_id = :tenant_id"
        )
        with pytest.raises(ExecutionParameterError):
            await execute_query(
                warehouse_session, validated, {},  # missing tenant_id
                timeout_ms=5000, row_cap=100,
            )

    async def test_extra_param_raises(self, warehouse_session: AsyncSession) -> None:
        validated = _make_validated(
            "SELECT id FROM public.orders WHERE tenant_id = :tenant_id"
        )
        with pytest.raises(ExecutionParameterError):
            await execute_query(
                warehouse_session, validated, {"tenant_id": TENANT_A, "extra": "val"},
                timeout_ms=5000, row_cap=100,
            )

    async def test_column_metadata_returned(self, warehouse_session: AsyncSession) -> None:
        validated = _make_validated(
            "SELECT id, status, total_amount FROM public.orders "
            "WHERE tenant_id = :tenant_id LIMIT 1"
        )
        result = await execute_query(
            warehouse_session, validated, {"tenant_id": TENANT_A},
            timeout_ms=5000, row_cap=1,
        )
        col_names = [c.name for c in result.columns]
        assert "id" in col_names
        assert "status" in col_names
        assert "total_amount" in col_names

    async def test_empty_result(self, warehouse_session: AsyncSession) -> None:
        validated = _make_validated(
            "SELECT id FROM public.orders WHERE tenant_id = :tenant_id AND status = 'nonexistent'"
        )
        result = await execute_query(
            warehouse_session, validated, {"tenant_id": TENANT_A},
            timeout_ms=5000, row_cap=100,
        )
        assert result.row_count == 0
        assert result.rows == []
        assert not result.truncated

    async def test_aggregation_query(self, warehouse_session: AsyncSession) -> None:
        validated = ValidatedSql(
            sql="SELECT COUNT(*) AS cnt, SUM(total_amount) AS total FROM public.orders "
                "WHERE tenant_id = :tenant_id",
            tables_referenced=[ORDERS_TABLE],
            parameters_used=["tenant_id"],
            has_aggregation=True,
            warnings=[],
        )
        result = await execute_query(
            warehouse_session, validated, {"tenant_id": TENANT_A},
            timeout_ms=5000, row_cap=100,
        )
        assert result.row_count == 1
        assert result.rows[0]["cnt"] == 3
