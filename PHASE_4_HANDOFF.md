# Phase 4 Handoff — Chart Planning & ECharts Option Building

## What was built

Phase 4 adds the presentation layer to `/api/v1/ask`. After SQL execution the pipeline now:
1. Detects any explicit chart-type request in the user's prompt (word-boundary regex).
2. Calls an LLM to pick the best chart type and field mapping — or falls back to a deterministic heuristic if no deployment is configured or the call fails.
3. Assembles a deterministic ECharts `option` object from per-type templates.
4. Returns `chart_spec`, `chart_type`, `summary`, and `notes` in the API response alongside the existing data/SQL fields.

The LLM never generates ECharts JSON directly — it only outputs a structured `ChartPlan` JSON that the deterministic builder converts to an ECharts option.

---

## New modules

| Path | Purpose |
|------|---------|
| `app/chart/__init__.py` | Package marker |
| `app/chart/errors.py` | `ChartPlannerFailedError`, `ChartPlanInvalidMappingError`, `ChartPlannerContentFilterError`, `ChartBuilderError` |
| `app/chart/schemas.py` | `ChartType` literal, `FieldMapping`, `ChartPlan` (with per-type field mapping validator), `BuiltChart`, `PlannedChart` |
| `app/chart/override.py` | `detect_user_chart_override()` — regex word-boundary matching on the user prompt |
| `app/chart/formatting.py` | `format_number()`, `format_axis_label()`, `group_small_categories()`, `pivot_rows_by()` |
| `app/chart/heuristics.py` | `heuristic_chart_plan()` — 9 ordered rules applied to result shape; `confidence = "low"` always |
| `app/chart/planner.py` | `plan_chart()` — LLM chart planner; tenacity retry on rate-limit; one malformed-response retry; grounding check |
| `app/chart/builder.py` | `build_chart()` — dispatches to template, extracts `_notes`, enforces 1 MB size cap |
| `app/chart/templates/bar.py` | Bar chart template |
| `app/chart/templates/stacked_bar.py` | Stacked bar chart template |
| `app/chart/templates/line.py` | Line chart template (time axis when x is date/datetime, `series_by` pivot) |
| `app/chart/templates/area.py` | Area chart template (filled line + stack) |
| `app/chart/templates/pie.py` | Donut pie chart template (`group_small_categories` if >max_categories) |
| `app/chart/templates/kpi.py` | KPI template (falls back to table sentinel if ≠ 1 row) |
| `app/chart/templates/table.py` | Table sentinel template (`_aiChartType: "table"`) |
| `app/chart/templates/scatter.py` | Scatter plot template (optional `color_by` series split) |
| `app/llm/prompts/system_chart_planner.txt` | System prompt: 8-type vocabulary, field mapping rules, title/summary rules |
| `app/llm/prompts/user_chart_planner_template.txt` | User turn: schema table, sample rows, override/assumption sections |

---

## Updated files

| Path | Change |
|------|--------|
| `app/config.py` | 9 new settings: `azure_openai_chart_planner_deployment`, `chart_planner_temperature`, `chart_planner_max_tokens`, `chart_planner_timeout_seconds`, `chart_summary_max_chars`, `chart_title_max_chars`, `chart_planner_sample_rows`, `chart_pie_max_categories`, `chart_bar_max_labeled_categories` |
| `app/observability/metrics.py` | `LLM_TOKENS` adds `stage` label (`sql`/`chart`); 5 new chart metrics: `CHART_PLANNER_DURATION`, `CHART_BUILDER_DURATION`, `CHART_TYPES`, `CHART_PLANNER_FALLBACK`, `CHART_SUMMARY_GROUNDING_VIOLATIONS` |
| `app/orchestration/schemas.py` | `PipelineTimings` adds `llm_chart_ms`, `chart_build_ms`; `AskPipelineResult` adds `chart: BuiltChart \| None` and `model_used_chart: str \| None`; imports `BuiltChart` from `app.chart.schemas` |
| `app/orchestration/ask_service.py` | Adds `_run_chart_stage()` method (heuristic override detection → LLM plan → heuristic fallback → deterministic build); wires into `ask()` between execution and final return; updates `LLM_TOKENS` calls to add `stage="sql"` |
| `app/api/v1/ask.py` | `_pipeline_result_to_response()` forwards `chart_spec`, `chart_type`, `summary`, `notes` from `AskPipelineResult.chart`; adds `llm_chart_ms`/`chart_build_ms` to `PipelineTimings` |
| `app/models/api.py` | `PipelineTimings` adds `llm_chart_ms`, `chart_build_ms`; `AskResponse` adds `chart_type`, `notes`; `chart_spec` and `summary` were already placeholders |
| `pyproject.toml` | Added `deepdiff>=7.0` to dev dependencies |

---

## New tests

| Path | What is tested |
|------|----------------|
| `tests/chart/test_override.py` | `detect_user_chart_override` — 22 parametrized cases including false-positive guards |
| `tests/chart/test_formatting.py` | `format_number`, `format_axis_label`, `group_small_categories`, `pivot_rows_by` — 20 unit tests |
| `tests/chart/test_heuristics.py` | `heuristic_chart_plan` — 12 rule-by-rule tests + confidence check |
| `tests/chart/test_builder.py` | `build_chart` — golden fixture tests (DeepDiff), structural assertions, 0-row path, pie truncation note, KPI multi-row fallback, internal key cleanup |
| `tests/chart/test_planner.py` | `plan_chart` — mock `_call_api`; success, content filter, malformed retry, dual malformed fail, unknown column, user override enforcement, grounding number stripping |
| `tests/chart/fixtures/golden_echarts/bar_region_revenue.json` | Golden ECharts option for a 3-region bar chart |
| `tests/chart/fixtures/golden_echarts/kpi_total_revenue.json` | Golden ECharts option for a single-value KPI |
| `tests/orchestration/test_ask_service_with_chart.py` | Chart populated on data outcome; `llm_chart_ms=0` when no deployment; `model_used_chart` propagation; LLM planner path with `plan_chart` mock; fallback on planner exception; `chart=None` on error outcome |
| `tests/api/test_ask_integration_with_chart.py` | HTTP: `chart_spec`, `chart_type`, `summary`, `notes` in response; null chart fields when `chart=None`; chart timings in response; clarification has no chart; table `_aiChartType` sentinel |

---

## Key design decisions

### LLM plans, Python builds
The LLM outputs a `ChartPlan` JSON (chart type + field mapping); Python assembles the ECharts option from per-type templates. This ensures the LLM can never emit malformed ECharts JSON and makes the output fully deterministic and testable.

### Heuristic always-on fallback
`_run_chart_stage()` never raises. Any failure in the LLM path silently falls back to `heuristic_chart_plan()`. This means the chart stage never fails the overall pipeline — a user always gets a chart (or a table fallback), not an error.

### Grounding check
Before returning, `_grounding_check()` uses a regex to find 3+ digit numbers in the LLM summary and strips any that don't appear in the data rows. This is a best-effort hallucination sniff, not a correctness proof. Stripped numbers are replaced with "several" and the `CHART_SUMMARY_GROUNDING_VIOLATIONS` counter is incremented.

### User override enforcement
If the user's prompt explicitly names a chart type (detected by `detect_user_chart_override`), that type is enforced even if the LLM returns a different one. The LLM is still called (with the override instruction prepended) so it provides a title, summary, and field mapping for the requested type.

### KPI multi-row fallback
The `build_kpi` template checks `len(rows) != 1` and returns a `_aiChartType: "table"` sentinel directly. The builder preserves `chart_type="kpi"` in the returned `BuiltChart` (what was planned), but the frontend uses `_aiChartType` to pick the renderer.

### `stage` label on `LLM_TOKENS`
`LLM_TOKENS.labels(direction=..., stage=...)` now requires a `stage` label (`"sql"` or `"chart"`). Any new LLM call site must provide this label.

---

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `ANALYTICS_AI_AZURE_OPENAI_CHART_PLANNER_DEPLOYMENT` | `""` | Chart planner model deployment name. Leave blank to skip LLM and use heuristic only. |
| `ANALYTICS_AI_CHART_PLANNER_TEMPERATURE` | `0.2` | Temperature for the chart planner (lower = more deterministic) |
| `ANALYTICS_AI_CHART_PLANNER_MAX_TOKENS` | `400` | Max tokens for the chart plan response |
| `ANALYTICS_AI_CHART_PLANNER_TIMEOUT_SECONDS` | `15` | HTTP timeout for the chart planner call |
| `ANALYTICS_AI_CHART_SUMMARY_MAX_CHARS` | `500` | Hard cap on the summary field |
| `ANALYTICS_AI_CHART_TITLE_MAX_CHARS` | `120` | Hard cap on the title field |
| `ANALYTICS_AI_CHART_PLANNER_SAMPLE_ROWS` | `10` | Number of sample rows sent to the chart planner LLM |
| `ANALYTICS_AI_CHART_PIE_MAX_CATEGORIES` | `8` | Max pie slices before "Other" grouping |
| `ANALYTICS_AI_CHART_BAR_MAX_LABELED_CATEGORIES` | `20` | Bar categories above this count suppress per-bar labels |

---

## Prometheus metrics (new in Phase 4)

| Metric | Type | Labels | Description |
|--------|------|--------|-------------|
| `chart_planner_duration_seconds` | Histogram | `outcome` (success/fallback/content_filter/rate_limited/error) | LLM chart planning call duration |
| `chart_builder_duration_seconds` | Histogram | `chart_type` | Deterministic ECharts builder duration |
| `chart_types_total` | Counter | `chart_type`, `source` (llm/heuristic) | Chart types produced |
| `chart_planner_fallback_total` | Counter | `reason` (failed/disabled/no_deployment) | Heuristic fallback invocations |
| `chart_summary_grounding_violations_total` | Counter | — | Numbers stripped from summaries by the grounding check |
| `llm_tokens_total` | Counter | `direction`, `stage` (sql/chart) | **Updated** — `stage` label added |

---

## Phase 5 seams

- **Chart feedback loop** — once users can click "wrong chart" in the UI, a correction endpoint can call `plan_chart()` again with the correction appended to the messages.
- **Multi-chart layouts** — `AskPipelineResult.chart` could become `list[BuiltChart]` if a single query result benefits from more than one visual.
- **Chart customisation** — the frontend could POST colour palette, title overrides, or axis labels back to a `/chart/customize` endpoint that wraps `build_chart()`.
- **Async builder** — currently synchronous; for very wide results (>10 k rows) a background task could stream the ECharts data array.
