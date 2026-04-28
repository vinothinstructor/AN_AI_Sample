# Phase 3 Handoff — AI Query Pipeline

## What was built

Phase 3 wires the AI brain into `/api/v1/ask`. The endpoint now runs a complete pipeline: retrieve schema context → build prompt → generate SQL → validate SQL → execute against the warehouse → return structured tabular rows.

### New modules

| Path | Purpose |
|------|---------|
| `app/sql/errors.py` | Typed exception hierarchy: `SqlValidationError` subtypes (13 rejection cases) + `SqlExecutionError` subtypes |
| `app/sql/schemas.py` | `QualifiedTableName`, `ValidatedSql`, `ExecutedColumn`, `ExecutionResult` |
| `app/sql/database.py` | Warehouse engine factory with read-only `server_settings` (asyncpg), pool, session helpers |
| `app/sql/validator.py` | sqlglot-based SQL validator — 13 rules, LIMIT enforcement, tenant-filter detection |
| `app/sql/executor.py` | Parameterized query executor with statement timeout, row cap, type serialisation |
| `app/llm/schemas.py` | `SqlGenerationResponse` (Pydantic model_validator enforces exactly one outcome) + `LlmSqlGeneration` |
| `app/llm/prompts/system_sql_generator.txt` | System prompt: role, output shapes, hard rules |
| `app/llm/prompts/user_turn_template.txt` | User turn: schema context, examples, question |
| `app/llm/prompt_builder.py` | tiktoken-budgeted prompt construction; truncates examples first, then sibling columns |
| `app/llm/chat.py` | Azure OpenAI wrapper: JSON-mode chat completions, malformed-response retry, rate-limit handling |
| `app/orchestration/schemas.py` | `AskPipelineResult`, `PipelineTimings`, `TokenUsage` |
| `app/orchestration/errors.py` | `OrchestrationError`, `PipelineError` |
| `app/orchestration/ask_service.py` | `AskService` — end-to-end pipeline orchestrator with validation retry |

### Updated files

| Path | Change |
|------|--------|
| `app/config.py` | Warehouse DB settings, chat completion settings, LLM budget/retry settings, `_validate_warehouse_db()` |
| `app/main.py` | Lifespan creates/disposes `warehouse_db_engine` |
| `app/api/v1/ask.py` | Endpoint replaced from stub to full pipeline via `AskService` |
| `app/api/v1/health.py` | Added `_check_warehouse_db()` as fourth readiness check |
| `app/models/api.py` | `AskResponse.type` extended; `data`, `assumptions`, `tokens_consumed`, `timings` fields added |
| `app/observability/metrics.py` | Pipeline duration, stage duration, outcomes, LLM calls/tokens, SQL errors |
| `pyproject.toml` | Added `sqlglot>=25.0`, `tiktoken>=0.9` |

### New tests

| Path | What is tested |
|------|----------------|
| `tests/sql/conftest.py` | Warehouse testcontainer, SEED_DATA, savepoint isolation |
| `tests/sql/test_validator.py` | 25 tests — one per rejection case + positive paths |
| `tests/sql/test_executor.py` | 9 tests — happy path, tenant isolation, row cap, timeout, parameter errors |
| `tests/llm/test_prompt_builder.py` | 24 tests — schema rendering, example rendering, token budget truncation |
| `tests/llm/test_chat.py` | 13 tests — happy path, malformed retry, rate limit, content filter |
| `tests/orchestration/test_ask_service.py` | 16 tests — real warehouse, mocked LLM; all outcome paths, tenant isolation, retry |
| `tests/api/test_ask_integration.py` | 15 tests — HTTP auth, request validation, engine guards, outcome mapping |

---

## Key design decisions

### Three-layer read-only enforcement

1. **asyncpg `server_settings`** — `default_transaction_read_only = on` at connection creation. The DB role itself cannot write even if the application tries.
2. **sqlglot validator** — all DML/DDL/forbidden-function statements are rejected before reaching the wire.
3. **`SET LOCAL statement_timeout`** — per-query kill switch prevents runaway reads.

### SQL parameter style

sqlglot's Postgres dialect expects `$N` positional parameters; SQLAlchemy and the LLM use `:name` named parameters. The validator pre-processes `:name` → `$N` before parsing, then restores names after AST rewrite. The executor passes named parameters to SQLAlchemy natively.

### Retry policy

- **LLM malformed response**: one automatic retry with a correction message appended to the conversation.
- **SQL validation failure**: one retry; the LLM receives the validation error message and its previous SQL, then generates a corrected statement. Configurable via `ANALYTICS_AI_LLM_RETRY_ON_VALIDATION_ERROR`.
- **LLM rate limit / 5xx**: three retries with exponential back-off (tenacity), handled inside `_call_api`.

### Token budget

tiktoken (`cl100k_base`) counts tokens before sending the prompt. If `llm_prompt_token_budget` is exceeded:
1. Examples are popped (last first) until within budget.
2. If still over budget, non-required-filter columns with `distance >= 0.3` are stripped from the schema context.
3. Required-filter columns and high-relevance columns (`distance < 0.3`) are never stripped.

### Tenant isolation

- The validator ensures `tenant_id = :tenant_id` appears in WHERE or JOIN ON for every tenant-scoped table.
- The executor enforces the `tenant_id` parameter is non-empty and present before executing.
- The DB session is read-only; no cross-tenant writes are possible.

---

## Configuration added (Phase 3)

| Variable | Default | Description |
|----------|---------|-------------|
| `ANALYTICS_AI_WAREHOUSE_DB_URL` | `""` | Read-only warehouse Postgres URL (`postgresql+asyncpg://`) |
| `ANALYTICS_AI_WAREHOUSE_DB_POOL_SIZE` | `3` | SQLAlchemy pool size |
| `ANALYTICS_AI_WAREHOUSE_DB_MAX_OVERFLOW` | `5` | Max pool overflow |
| `ANALYTICS_AI_WAREHOUSE_DB_POOL_RECYCLE_SECONDS` | `1800` | Connection recycle |
| `ANALYTICS_AI_WAREHOUSE_STATEMENT_TIMEOUT_MS` | `30000` | Per-query kill timeout |
| `ANALYTICS_AI_WAREHOUSE_ROW_CAP` | `10000` | Max rows per query |
| `ANALYTICS_AI_AZURE_OPENAI_CHAT_DEPLOYMENT` | `""` | Chat model deployment name |
| `ANALYTICS_AI_AZURE_OPENAI_CHAT_TEMPERATURE` | `0.0` | LLM temperature |
| `ANALYTICS_AI_AZURE_OPENAI_CHAT_MAX_TOKENS` | `800` | Max completion tokens |
| `ANALYTICS_AI_AZURE_OPENAI_CHAT_TIMEOUT_SECONDS` | `30` | Chat call timeout |
| `ANALYTICS_AI_LLM_PROMPT_TOKEN_BUDGET` | `12000` | Prompt token limit |
| `ANALYTICS_AI_LLM_RETRY_ON_VALIDATION_ERROR` | `true` | Retry SQL on validation failure |

---

## Phase 4 seams

Phase 4 will add chart spec generation and a natural-language summary. The following hooks are already in place:

- `AskResponse.chart_spec: dict | None` — reserved field, currently always `null`.
- `AskResponse.summary: str | None` — reserved field, currently always `null`.
- `AskPipelineResult.outcome` already carries `"data"` — Phase 4 adds chart spec to the data outcome without changing the response structure.
- The LLM system prompt has a hard rule that the AI generates SQL only — Phase 4 adds a second LLM call for chart spec on top of the existing result.

The `/ask` endpoint does **not** cache; Phase 4 may optionally add a TTL cache keyed on `(prompt_hash, tenant_id)`.

---

## Known limitations

- The LLM can only generate queries against tables in the allow-list. Tables added to `metadata/tables.yaml` after startup require a restart (allow-list is loaded at pipeline time from the metadata DB, not cached at startup).
- Row-level security relies entirely on the `tenant_id = :tenant_id` filter. If the metadata or LLM prompt is somehow compromised to omit the filter, the validator rejects the query. The DB role itself does not enforce RLS independently.
- `pg_sleep` and similar timing-based queries are blocked by the validator, but are also limited by `statement_timeout` as a second line of defense.
