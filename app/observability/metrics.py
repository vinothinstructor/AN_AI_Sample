from __future__ import annotations

from prometheus_client import Counter, Histogram

HTTP_REQUESTS = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status"],
)

HTTP_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

AUTH_FAILURES = Counter(
    "auth_failures_total",
    "Authentication failures by reason",
    ["reason"],
)

JWKS_REFRESH = Counter(
    "jwks_refresh_total",
    "JWKS refresh attempts",
    ["outcome"],
)

# ── RAG / metadata store metrics ─────────────────────────────────────────────

RAG_RETRIEVAL_DURATION = Histogram(
    "rag_retrieval_duration_seconds",
    "Duration of RAG retrieval operations",
    ["operation"],  # "columns", "examples", "context"
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5),
)

RAG_RETRIEVAL_RESULTS = Histogram(
    "rag_retrieval_results_count",
    "Number of items returned from RAG retrieval",
    ["operation"],
    buckets=(0, 1, 2, 3, 5, 8, 10, 15, 20),
)

EMBEDDING_CALLS = Counter(
    "embedding_calls_total",
    "Total embedding API calls",
    ["outcome"],  # "ok", "rate_limited", "error"
)

EMBEDDING_TOKENS = Counter(
    "embedding_tokens_total",
    "Approximate tokens sent to the embedding API",
)

METADATA_DB_QUERY_DURATION = Histogram(
    "metadata_db_query_duration_seconds",
    "Duration of metadata DB queries",
    ["operation"],
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
)

# ── Ask pipeline metrics (Phase 3) ───────────────────────────────────────────

ASK_PIPELINE_DURATION = Histogram(
    "ask_pipeline_duration_seconds",
    "End-to-end duration of the /ask pipeline",
    ["outcome"],
    buckets=(0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0),
)

ASK_PIPELINE_STAGE_DURATION = Histogram(
    "ask_pipeline_stage_duration_seconds",
    "Duration of individual pipeline stages",
    ["stage"],  # retrieval, prompt_build, llm_call, validation, execution
    buckets=(0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 15.0),
)

ASK_PIPELINE_OUTCOMES = Counter(
    "ask_pipeline_outcomes_total",
    "Count of /ask pipeline outcomes",
    ["outcome"],  # data, clarification, out_of_scope, error
)

SQL_VALIDATION_REJECTIONS = Counter(
    "sql_validation_rejections_total",
    "SQL validation rejections by reason code",
    ["reason"],
)

SQL_EXECUTION_ERRORS = Counter(
    "sql_execution_errors_total",
    "Warehouse SQL execution errors by reason",
    ["reason"],  # timeout, connection, other
)

LLM_CALLS = Counter(
    "llm_calls_total",
    "LLM chat completion calls by outcome",
    ["outcome"],  # success, clarification, out_of_scope, malformed_retry, malformed_fail, rate_limited, content_filter
)

LLM_TOKENS = Counter(
    "llm_tokens_total",
    "Cumulative LLM token usage",
    ["direction", "stage"],  # direction: input/output; stage: sql/chart
)

WAREHOUSE_DB_POOL_CHECKED_OUT = Counter(
    "warehouse_db_pool_checked_out_total",
    "Cumulative warehouse DB pool connections checked out",
)

# ── Chart pipeline metrics (Phase 4) ─────────────────────────────────────────

CHART_PLANNER_DURATION = Histogram(
    "chart_planner_duration_seconds",
    "Duration of the LLM chart planning call",
    ["outcome"],  # success, fallback, content_filter, rate_limited, error
    buckets=(0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0, 15.0),
)

CHART_BUILDER_DURATION = Histogram(
    "chart_builder_duration_seconds",
    "Duration of the deterministic ECharts option builder",
    ["chart_type"],
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25),
)

CHART_TYPES = Counter(
    "chart_types_total",
    "Chart types produced, by source",
    ["chart_type", "source"],  # source: llm, heuristic
)

CHART_PLANNER_FALLBACK = Counter(
    "chart_planner_fallback_total",
    "Times the heuristic fallback was used instead of the LLM planner",
    ["reason"],  # failed, disabled, no_deployment
)

CHART_SUMMARY_GROUNDING_VIOLATIONS = Counter(
    "chart_summary_grounding_violations_total",
    "Numbers stripped from chart summaries by the grounding check",
)
