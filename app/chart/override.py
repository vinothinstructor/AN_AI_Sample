from __future__ import annotations

import re

from app.chart.schemas import ChartType

# Ordered most-specific to least-specific so earlier patterns win on ambiguous input.
_PATTERNS: list[tuple[re.Pattern[str], ChartType]] = [
    (re.compile(r"\bstacked[\s_-]?bar(?:\s+(?:chart|graph))?\b", re.IGNORECASE), "stacked_bar"),
    (re.compile(r"\bscatter[\s_-]?plot\b", re.IGNORECASE), "scatter"),
    (re.compile(r"\bsingle[\s_-]?number\b", re.IGNORECASE), "kpi"),
    (re.compile(r"\bas\s+a\s+kpi\b", re.IGNORECASE), "kpi"),
    (re.compile(r"\bkpi\b", re.IGNORECASE), "kpi"),
    (re.compile(r"\barea[\s_-]?chart\b", re.IGNORECASE), "area"),
    (re.compile(r"\bline[\s_-]?(?:chart|graph)\b", re.IGNORECASE), "line"),
    (re.compile(r"\bpie[\s_-]?(?:chart|graph)\b", re.IGNORECASE), "pie"),
    # "bar chart" / "bar graph" — word boundary prevents "barbell" false positive
    (re.compile(r"\bbar[\s_-]?(?:chart|graph)\b", re.IGNORECASE), "bar"),
    (re.compile(r"\bas\s+(?:a\s+)?bar\b", re.IGNORECASE), "bar"),
    # Table / raw data
    (re.compile(r"\bin\s+table\s+form\b", re.IGNORECASE), "table"),
    (re.compile(r"\bas\s+(?:a\s+)?(?:raw\s+data|table)\b", re.IGNORECASE), "table"),
]


def detect_user_chart_override(prompt: str) -> ChartType | None:
    """
    Scan the user's prompt for an explicit chart-type request.

    Returns the most specific matching ChartType, or None if no match.
    Word-boundary matching prevents false positives (e.g. "barbell" ≠ "bar").
    """
    for pattern, chart_type in _PATTERNS:
        if pattern.search(prompt):
            return chart_type
    return None
