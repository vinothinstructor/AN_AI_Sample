# Analytics AI Backend — Phase 4

FastAPI backend for the AI analytics feature. Accepts natural-language questions, generates and validates SQL against a read-only warehouse, executes the query, then picks the best chart type and assembles a deterministic ECharts option — all returned in a single JSON response.

## Prerequisites

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) (`brew install uv` on macOS)
- Docker (for containerized runs and integration tests via testcontainers)
- A running Keycloak instance (or use the test token script for local dev without one)
- Azure OpenAI resource with `text-embedding-3-small`, a chat-completion deployment (e.g. `gpt-4o`), and optionally a separate chart-planner deployment
- Two separate Postgres instances: one for metadata (pgvector), one as the read-only warehouse

## Quick Start

```bash
# 1. Install dependencies
uv sync

# 2. Configure environment
cp .env.example .env
# Edit .env — at minimum set ANALYTICS_AI_KEYCLOAK_* variables

# 3. Start the server
./scripts/dev_server.sh
# Or manually:
uv run uvicorn app.main:app --reload

# 4. Open API docs
open http://localhost:8000/docs

# 5. Generate a test JWT (no Keycloak needed for local testing)
uv run scripts/make_test_token.py --roles admin
```

## Running Tests

```bash
uv run pytest                              # run all tests
uv run pytest -v --tb=short               # verbose
uv run pytest tests/test_auth.py -v       # single file
uv run pytest --cov=app --cov-report=html # coverage HTML report
```

Coverage target: ≥90% overall, ≥95% on `app/auth/` and error-handling code.

## Linting and Type Checking

```bash
uv run ruff check .          # lint
uv run ruff format --check . # format check
uv run ruff format .         # auto-format
uv run mypy app/             # strict type check
```

## Docker

```bash
# Build
docker build -t analytics-ai-backend:dev .

# Run with minimum env vars (local mode, no real Keycloak)
docker run -p 8000:8000 \
  -e ANALYTICS_AI_ENVIRONMENT=local \
  -e ANALYTICS_AI_KEYCLOAK_JWKS_URI=http://keycloak:8080/realms/dev/protocol/openid-connect/certs \
  -e ANALYTICS_AI_KEYCLOAK_ISSUER=http://keycloak:8080/realms/dev \
  -e ANALYTICS_AI_KEYCLOAK_AUDIENCE=analytics-ai \
  analytics-ai-backend:dev

# Healthcheck
curl http://localhost:8000/health/live
```

## Warehouse DB Setup

The warehouse DB is a separate read-only Postgres instance. The application user must have **only SELECT** privileges on allowlisted tables — writes are also blocked at the session level via `default_transaction_read_only = on`.

```sql
-- Create a read-only role (run as superuser on the warehouse)
CREATE ROLE analytics_readonly NOLOGIN;
GRANT CONNECT ON DATABASE warehouse TO analytics_readonly;
GRANT USAGE ON SCHEMA public TO analytics_readonly;
GRANT SELECT ON TABLE public.orders, public.products TO analytics_readonly;

-- Create the login user
CREATE USER analytics_app WITH PASSWORD 'secret' IN ROLE analytics_readonly;
```

Then set in `.env`:
```
ANALYTICS_AI_WAREHOUSE_DB_URL=postgresql+asyncpg://analytics_app:secret@warehouse-host:5432/warehouse
```

The metadata DB must be on a **different host** (enforced by config validation in non-local environments).

To register tables with the AI (so the LLM knows their schema), add entries to `metadata/tables.yaml` and run:
```bash
uv run python scripts/seed_metadata.py
```

See `PHASE_2_HANDOFF.md` for the full metadata workflow.

## API Endpoints

| Method | Path | Auth | Description |
|--------|------|------|-------------|
| GET | `/health/live` | None | Liveness probe |
| GET | `/health` | None | Liveness alias |
| GET | `/health/ready` | None | Readiness probe (checks all deps) |
| GET | `/health/startup` | None | Startup probe |
| POST | `/api/v1/ask` | Bearer JWT | Natural-language analytics query |
| GET | `/metrics` | None (internal) | Prometheus metrics |
| GET | `/docs` | None | OpenAPI docs (non-prod only) |

### POST /api/v1/ask

**Request:**
```json
{ "prompt": "How many orders were completed last week?" }
```

**Response (data):**
```json
{
  "type": "data",
  "data": { "columns": [...], "rows": [...], "row_count": 3, "truncated": false },
  "chart_spec": { "title": {"text": "Orders by Status"}, "series": [...] },
  "chart_type": "bar",
  "summary": "Three orders are shown across two statuses.",
  "notes": [],
  "sql": "SELECT ...",
  "assumptions": [],
  "model_used": "gpt-4o",
  "tokens_consumed": { "prompt": 800, "completion": 120, "total": 920 },
  "timings": {
    "retrieval_ms": 45, "llm_ms": 1200, "execution_ms": 8,
    "llm_chart_ms": 180, "chart_build_ms": 2, "total_ms": 1460
  }
}
```

`chart_spec` is an ECharts `option` object. The frontend passes it directly to `echarts.setOption(chart_spec)`.
When `chart_type` is `"table"`, `chart_spec._aiChartType == "table"` signals the widget to use its HTML table renderer instead of ECharts.

**Response (clarification):** `"type": "clarification"` with `"content"` asking for more information.
**Response (out of scope):** `"type": "text"` with a static message.
**Response (error):** `"type": "error"` with `"content"` describing the failure.

## Architecture Overview

```
app/
  config.py           — pydantic-settings, env prefix ANALYTICS_AI_
  logging_config.py   — structlog + stdlib routing
  main.py             — FastAPI app, lifespan, middleware wiring
  auth/               — Keycloak JWT validation (JWKS cache, RS256)
  api/v1/             — Route handlers: health + ask
  chart/              — Chart planning, building, heuristic fallback (Phase 4)
  llm/                — Azure OpenAI prompt builder, chat wrapper, schemas
  middleware/         — Request ID, access log
  models/             — Pydantic request/response models
  observability/      — OTel tracing, Prometheus metrics
  orchestration/      — AskService: end-to-end pipeline orchestration
  rag/                — Metadata retrieval, embeddings, repository
  sql/                — Warehouse connection, SQL validator, executor
```

### /ask pipeline (Phase 4)

```
POST /api/v1/ask
  │
  ├─ 1. Retrieve — embed query → vector search metadata DB → RetrievalContext
  ├─ 2. Build prompt — tiktoken-budgeted system+user messages
  ├─ 3. LLM call — Azure OpenAI chat completions (json_object mode)
  ├─ 4. Validate SQL — sqlglot AST: 13 checks, three read-only layers
  │      └─ retry once on validation failure (correction message appended)
  ├─ 5. Execute — parameterized, timeout-gated, row-capped warehouse query
  ├─ 6. Chart plan — LLM picks chart type + field mapping (heuristic fallback)
  └─ 7. Chart build — deterministic ECharts option assembled from templates
```

SQL validation rules: [`docs/sql_validator_rules.md`](docs/sql_validator_rules.md).
Chart type vocabulary: [`docs/chart_vocabulary.md`](docs/chart_vocabulary.md).

## Troubleshooting

**Keycloak JWKS not reachable**
The app starts and logs a warning — it does not crash. Subsequent requests fail with 401. Check `ANALYTICS_AI_KEYCLOAK_JWKS_URI` is reachable from the container's network. In a VNet, ensure the Keycloak internal DNS resolves.

**Azure OpenAI private endpoint**
Ensure the container is in the VNet with DNS resolution for `*.openai.azure.com` routed to the private endpoint IP. The app degrades gracefully if AOAI is unreachable (health shows `degraded`, `/ask` still accepts requests but Phase 3 LLM calls will fail).

**JWT validation fails in local dev**
Use `uv run scripts/make_test_token.py` to generate tokens signed with the test keypair. The test JWKS is served in-memory during tests only — for actual local dev against Keycloak, set the real Keycloak JWKS URI.

**`mypy` errors on third-party libs**
The `[[tool.mypy.overrides]]` section in `pyproject.toml` suppresses missing stubs for `jose`, `prometheus_client`, `opentelemetry`, and `uvicorn`. If you add new dependencies, add them there if stubs are unavailable.

---

## Production Readiness Checklist

Items deferred to future phases — tracked here so nothing falls through:

- [ ] **Rate limiting** (Phase 7): per-user, per-tenant limits on `/api/v1/ask`. Seam marked with `# TODO(Phase 7)` in `ask.py`.
- [ ] **Audit log persistence** (Phase 7): structured log events are emitted; pipe them to Azure Log Analytics via Diagnostic Settings.
- [ ] **Redis for distributed state** (Phase 7): currently in-memory only (JWKS cache, health cache). Move to Redis if multi-replica deployment requires shared cache.
- [ ] **Azure Key Vault integration** (Phase 7): secrets currently from env vars. Wire `DefaultAzureCredential` to Key Vault references.
- [x] **`/api/v1/ask` SQL pipeline** (Phase 3): retrieve → prompt → LLM → validate → execute. Chart and summary deferred to Phase 4.
- [ ] **Chart spec + NL summary** (Phase 4): `chart_spec` and `summary` fields reserved in AskResponse.
- [ ] **ACR image push** (Phase 7): CI currently builds but does not push. Add ACR credentials and `docker push` step.
- [ ] **Deployment manifests** (Phase 7): Bicep / Terraform for Azure Container Apps, VNet, private endpoints.
- [ ] **API versioning** (future): `/api/v2` if breaking changes needed. No deprecation headers yet.
- [ ] **CSP headers** (ingress): Content-Security-Policy set at ingress/widget level, not here.
- [x] **Structured prompt-hash logging** (Phase 3): SHA-256 of prompt logged at DEBUG; PII never at INFO+.
- [x] **Token count logging** (Phase 3): `tokens_consumed` populated in `AskResponse`.
- [ ] **Multi-table metadata** (Phase 2+): extend `metadata/tables.yaml` with new table descriptors — skeleton supports N tables.
