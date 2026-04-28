"""Tests for app/chart/formatting.py."""
from __future__ import annotations

import pytest

from app.chart.formatting import (
    format_axis_label,
    format_number,
    group_small_categories,
    pivot_rows_by,
)


# ── format_number ─────────────────────────────────────────────────────────────


def test_format_number_integer() -> None:
    assert format_number(1234567) == "1,234,567"


def test_format_number_small_integer() -> None:
    assert format_number(42) == "42"


def test_format_number_float_with_decimals() -> None:
    assert format_number(1234.56) == "1,234.56"


def test_format_number_float_trailing_zeros_stripped() -> None:
    assert format_number(1234.0) == "1,234"


def test_format_number_compact_millions() -> None:
    assert format_number(2_500_000, compact=True) == "2.5M"


def test_format_number_compact_thousands() -> None:
    assert format_number(1_500, compact=True) == "1.5K"


def test_format_number_compact_small_returns_plain() -> None:
    assert format_number(999, compact=True) == "999"


def test_format_number_negative() -> None:
    assert format_number(-42500) == "-42,500"


# ── format_axis_label ─────────────────────────────────────────────────────────


def test_format_axis_label_number_type() -> None:
    assert format_axis_label(1234, "number") == "1,234"


def test_format_axis_label_integer_type() -> None:
    assert format_axis_label(500, "integer") == "500"


def test_format_axis_label_string_passthrough() -> None:
    assert format_axis_label("Jan 2024", "string") == "Jan 2024"


def test_format_axis_label_none_returns_empty() -> None:
    assert format_axis_label(None, "string") == ""


# ── group_small_categories ────────────────────────────────────────────────────


def test_group_small_categories_no_trim_needed() -> None:
    rows = [{"cat": "A", "val": 10}, {"cat": "B", "val": 20}]
    result = group_small_categories(rows, "cat", "val", max_categories=8)
    assert result == rows


def test_group_small_categories_trims_to_other() -> None:
    rows = [{"cat": str(i), "val": i + 1} for i in range(10)]
    result = group_small_categories(rows, "cat", "val", max_categories=4)
    assert len(result) == 4
    category_names = [r["cat"] for r in result]
    assert "Other" in category_names


def test_group_small_categories_other_value_is_sum_of_rest() -> None:
    rows = [{"cat": str(i), "val": float(i + 1)} for i in range(5)]
    result = group_small_categories(rows, "cat", "val", max_categories=3)
    other_row = next(r for r in result if r["cat"] == "Other")
    # top 2 are val=5 and val=4 (0-indexed rows 4 and 3)
    # other = sum of vals 1+2+3 = 6.0
    assert other_row["val"] == pytest.approx(6.0)


def test_group_small_categories_top_rows_are_largest() -> None:
    rows = [{"cat": "small", "val": 1}, {"cat": "big", "val": 100}, {"cat": "medium", "val": 50}]
    result = group_small_categories(rows, "cat", "val", max_categories=2)
    assert result[0]["cat"] == "big"


# ── pivot_rows_by ─────────────────────────────────────────────────────────────


def test_pivot_rows_by_basic() -> None:
    rows = [
        {"month": "Jan", "region": "North", "sales": 100},
        {"month": "Jan", "region": "South", "sales": 200},
        {"month": "Feb", "region": "North", "sales": 150},
        {"month": "Feb", "region": "South", "sales": 250},
    ]
    result = pivot_rows_by(rows, pivot_col="region", value_col="sales", category_col="month")
    assert set(result.keys()) == {"North", "South"}
    # categories sorted: Jan, Feb
    assert result["North"] == [100, 150]
    assert result["South"] == [200, 250]


def test_pivot_rows_by_missing_combinations_fill_zero() -> None:
    rows = [
        {"month": "Jan", "region": "North", "sales": 100},
        {"month": "Feb", "region": "South", "sales": 250},
    ]
    result = pivot_rows_by(rows, pivot_col="region", value_col="sales", category_col="month")
    assert result["North"] == [100, 0]   # Jan=100, Feb=0 (missing)
    assert result["South"] == [0, 250]   # Jan=0 (missing), Feb=250
