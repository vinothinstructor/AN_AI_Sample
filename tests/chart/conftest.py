"""Shared fixtures for chart unit tests."""
from __future__ import annotations

import pytest

from app.sql.schemas import ExecutedColumn, ExecutionResult


def make_result(
    columns: list[tuple[str, str]],
    rows: list[dict],
    *,
    truncated: bool = False,
) -> ExecutionResult:
    """Build an ExecutionResult from (name, type) pairs + row dicts."""
    cols = [ExecutedColumn(name=n, type=t) for n, t in columns]
    return ExecutionResult(
        columns=cols,
        rows=rows,
        row_count=len(rows),
        truncated=truncated,
        execution_ms=0,
        sql_executed="SELECT 1",
    )


@pytest.fixture
def bar_result() -> ExecutionResult:
    return make_result(
        [("region", "string"), ("revenue", "number")],
        [
            {"region": "North", "revenue": 1200},
            {"region": "South", "revenue": 950},
            {"region": "East", "revenue": 1500},
        ],
    )


@pytest.fixture
def line_result() -> ExecutionResult:
    return make_result(
        [("order_date", "date"), ("count", "integer")],
        [
            {"order_date": "2024-01-01", "count": 10},
            {"order_date": "2024-02-01", "count": 15},
            {"order_date": "2024-03-01", "count": 12},
        ],
    )


@pytest.fixture
def kpi_result() -> ExecutionResult:
    return make_result(
        [("total_revenue", "number")],
        [{"total_revenue": 42500.0}],
    )


@pytest.fixture
def pie_result() -> ExecutionResult:
    return make_result(
        [("category", "string"), ("amount", "number")],
        [
            {"category": "A", "amount": 100},
            {"category": "B", "amount": 200},
            {"category": "C", "amount": 150},
            {"category": "D", "amount": 80},
        ],
    )


@pytest.fixture
def wide_result() -> ExecutionResult:
    return make_result(
        [
            ("id", "integer"), ("name", "string"), ("email", "string"),
            ("age", "integer"), ("city", "string"), ("score", "number"),
        ],
        [{"id": 1, "name": "Alice", "email": "a@b.com", "age": 30, "city": "NYC", "score": 95.5}],
    )


@pytest.fixture
def empty_result() -> ExecutionResult:
    return make_result([("count", "integer")], [])


@pytest.fixture
def stacked_result() -> ExecutionResult:
    return make_result(
        [("region", "string"), ("category", "string"), ("sales", "number")],
        [
            {"region": "North", "category": "A", "sales": 100},
            {"region": "North", "category": "B", "sales": 200},
            {"region": "South", "category": "A", "sales": 80},
            {"region": "South", "category": "B", "sales": 150},
        ],
    )
