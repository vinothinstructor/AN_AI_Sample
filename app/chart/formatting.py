from __future__ import annotations

from typing import Any


def format_number(value: int | float, *, compact: bool = False) -> str:
    """Format a number with thousands separators or compact K/M suffix."""
    if compact:
        abs_val = abs(float(value))
        if abs_val >= 1_000_000:
            return f"{value / 1_000_000:.1f}M"
        if abs_val >= 1_000:
            return f"{value / 1_000:.1f}K"

    if isinstance(value, float):
        # Remove trailing zeros after two decimal places
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{int(value):,}"


def format_axis_label(value: Any, column_type: str) -> str:
    """Return a display string for an axis label given its column type."""
    if column_type in ("number", "integer"):
        try:
            return format_number(float(value))
        except (TypeError, ValueError):
            return str(value)
    # datetime, date, string, other — pass through as-is
    return str(value) if value is not None else ""


def group_small_categories(
    rows: list[dict[str, Any]],
    category_col: str,
    value_col: str,
    *,
    max_categories: int = 8,
) -> list[dict[str, Any]]:
    """
    Keep the top `max_categories - 1` categories by value; merge the rest into "Other".

    Returns a list of {category_col: ..., value_col: ...} dicts ordered descending by value.
    If the input already has ≤ max_categories rows, returns it unchanged.
    """
    if len(rows) <= max_categories:
        return list(rows)

    # Sort descending by value
    def _val(row: dict[str, Any]) -> float:
        try:
            return float(row[value_col])
        except (KeyError, TypeError, ValueError):
            return 0.0

    sorted_rows = sorted(rows, key=_val, reverse=True)
    top = sorted_rows[: max_categories - 1]
    other_value = sum(_val(r) for r in sorted_rows[max_categories - 1 :])

    result = list(top)
    if other_value > 0:
        other_row = {k: v for k, v in top[0].items()}
        other_row[category_col] = "Other"
        other_row[value_col] = other_value
        result.append(other_row)
    return result


def pivot_rows_by(
    rows: list[dict[str, Any]],
    pivot_col: str,
    value_col: str,
    category_col: str,
) -> dict[str, list[Any]]:
    """
    Pivot rows so each unique value of `pivot_col` becomes a series.

    Returns {pivot_value: [value_for_each_category]} where the order of values matches
    the sorted order of unique `category_col` values.

    Missing (category, pivot_value) combinations are filled with 0.
    """
    categories: list[Any] = sorted({row[category_col] for row in rows if category_col in row})
    pivot_values: list[Any] = sorted({row[pivot_col] for row in rows if pivot_col in row})

    # Build lookup: (category, pivot_value) -> numeric value
    lookup: dict[tuple[Any, Any], Any] = {}
    for row in rows:
        cat = row.get(category_col)
        pv = row.get(pivot_col)
        val = row.get(value_col, 0)
        if cat is not None and pv is not None:
            lookup[(cat, pv)] = val

    return {
        str(pv): [lookup.get((cat, pv), 0) for cat in categories]
        for pv in pivot_values
    }
