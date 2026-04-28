# Chart Vocabulary

The chart planner can choose from exactly 8 chart types. The LLM is constrained to this vocabulary; the deterministic builder assembles the ECharts option from a per-type template.

---

## `bar`

Vertical bars with one categorical x-axis and one or more numeric y-series.

**Use when:** comparing values across discrete categories (e.g. revenue by region, orders by status).

**Field mapping:**
| Field | Required | Description |
|-------|----------|-------------|
| `x`   | ✓ | Categorical column for the x-axis |
| `y`   | ✓ | One or more numeric columns (one bar series each) |

**Example prompt:** "Show total revenue by region"

---

## `stacked_bar`

Like `bar`, but series stack on top of each other to show part-to-whole at each category.

**Use when:** you want to compare totals AND the contribution of sub-categories (e.g. orders by status per region).

**Field mapping:**
| Field | Required | Description |
|-------|----------|-------------|
| `x`       | ✓ | Categorical column for the x-axis |
| `y`       | ✓ | One or more numeric columns (one stacked layer each) |
| `series_by` | — | Advisory only — the builder uses `y` columns as stacks |

---

## `line`

Connected data points on an ordered or time-based x-axis.

**Use when:** the x-axis is a date, timestamp, or an ordered sequence and you want to show trend or change over time.

**Field mapping:**
| Field | Required | Description |
|-------|----------|-------------|
| `x`       | ✓ | Date/datetime/ordered column |
| `y`       | ✓ | One or more numeric columns (one line series each) |
| `series_by` | — | If set with a single y-column, pivots rows into one line per unique `series_by` value |

When `x` is a `date` or `datetime` column, ECharts uses a `"time"` axis and series data is `[timestamp, value]` pairs.

---

## `area`

Like `line` but with filled area beneath each line. Series stack by default.

**Use when:** showing cumulative totals or part-of-whole over time.

**Field mapping:** same as `line`.

---

## `pie`

A donut chart (inner radius 30%, outer 70%) for a single categorical dimension and single numeric measure.

**Use when:** there are ≤ 12 categories and the measure is a meaningful proportion (share, percentage, breakdown).

**Field mapping:**
| Field | Required | Description |
|-------|----------|-------------|
| `category` | ✓ | Categorical column (slice labels) |
| `value`    | ✓ | Numeric column (slice sizes) |

When there are more than `chart_pie_max_categories` slices (default 8), the smallest categories are merged into an "Other" slice. A note is added to `BuiltChart.notes`.

---

## `kpi`

A large centered number — the canonical single-metric display.

**Use when:** the result is exactly 1 row and 1 numeric column (a count, sum, or single metric).

**Field mapping:**
| Field | Required | Description |
|-------|----------|-------------|
| `y`   | ✓ | Single numeric column to display |

If the result has ≠ 1 row, the builder automatically falls back to `table` and adds a note.

Numbers are formatted with thousands separators (e.g. `42,500`).

---

## `table`

Raw tabular display rendered as an HTML table by the frontend widget.

**Use when:** no other chart type fits — data is too wide, has many columns, or the result set is heterogeneous.

**Field mapping:** all fields left null/empty.

The `echarts_option` for `table` contains a sentinel:
```json
{
  "_aiChartType": "table",
  "columns": [{"name": "...", "type": "..."}],
  "rows": [...]
}
```
The frontend detects `_aiChartType == "table"` and routes to its HTML table renderer instead of ECharts.

---

## `scatter`

Two numeric dimensions plotted as points. Optional categorical color grouping.

**Use when:** showing correlation or distribution between two numeric measures.

**Field mapping:**
| Field | Required | Description |
|-------|----------|-------------|
| `x`       | ✓ | Numeric column for the x-axis |
| `y`       | ✓ | Numeric column for the y-axis (first entry in the list) |
| `color_by` | — | If set, splits points into separate series by unique values of this column |

---

## Fallback behaviour

The chart pipeline never fails the overall `/ask` response:

1. **LLM planner** — called first if `ANALYTICS_AI_AZURE_OPENAI_CHART_PLANNER_DEPLOYMENT` is set.
2. **Malformed response** — retried once with a correction message. Fails after 2 attempts.
3. **Any planner error** — heuristic fallback is used automatically. A `chart_planner_fallback_total` Prometheus counter is incremented.
4. **No deployment configured** — heuristic is used directly.

The heuristic applies 9 deterministic rules based on the result shape (column types and row count) without any LLM call. All heuristic plans have `confidence = "low"`.

## User override

If the user's prompt explicitly names a chart type, the planner detects it and enforces it regardless of what the LLM would have chosen:

| Phrase | Resolved type |
|--------|---------------|
| `bar chart` / `bar graph` | `bar` |
| `stacked bar chart` | `stacked_bar` |
| `line chart` / `line graph` | `line` |
| `area chart` | `area` |
| `pie chart` / `pie graph` | `pie` |
| `kpi` / `as a kpi` / `single number` | `kpi` |
| `scatter plot` | `scatter` |
| `in table form` / `as a table` | `table` |

Word-boundary matching prevents false positives (e.g. "barbell" does not trigger `bar`).
Most-specific pattern wins (e.g. "stacked bar chart" → `stacked_bar`, not `bar`).
