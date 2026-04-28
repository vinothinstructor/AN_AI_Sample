# Phase 1 Handoff — Seams and TODOs for Future Phases

This document records every intentional seam, stub, and deferred item left in the Phase 1 skeleton. Future phases should close these in the order listed.

---

## Phase 2 — Database and Metadata

| Seam | Location | Notes |
|------|----------|-------|
| No DB connection | `app/main.py` lifespan | Add SQLAlchemy async engine init here, close in shutdown |
| No metadata store | `app/` (new `metadata/` dir) | Add table/column descriptors consumed by Phase 3 LLM logic |
| No migration runner | `scripts/` | Add Alembic init + first migration for metadata tables |

## Phase 3–4 — LLM Logic

| Seam | Location | Notes |
|------|----------|-------|
| Stub `/ask` handler | `app/api/v1/ask.py:25` | Replace stub return with actual LLM pipeline call |
| `model_used` is null | `app/models/api.py` `AskResponse` | Populate from LLM response in Phase 3 |
| `tokens_consumed` is null | `app/models/api.py` `AskResponse` | Populate from LLM usage metadata |
| `chart_spec` is null | `app/models/api.py` `AskResponse` | Phase 4: chart generation pipeline sets this |
| `sql` is null | `app/models/api.py` `AskResponse` | Phase 3: SQL generation step sets this |
| Rate-limit comment | `app/api/v1/ask.py:20` | `# TODO(Phase 7): apply rate limit here` |

## Phase 7 — Hardening, Infra, and Rate Limiting

| Seam | Location | Notes |
|------|----------|-------|
| Rate limiting | `app/api/v1/ask.py:20` | Implement middleware or decorator; use Redis for distributed counter |
| Redis state | `app/main.py` lifespan | Add Redis client init, store on `app.state.redis` |
| Key Vault | `app/config.py` | Replace env var secrets with `SecretClient` lookups via `DefaultAzureCredential` |
| ACR push | `.github/workflows/ci.yml` | Add `docker/login-action` + push step; currently builds only |
| Deployment manifests | `infra/` (new dir) | Bicep / Terraform for Container Apps, VNet, private endpoints |
| Audit log sink | `app/api/v1/ask.py` | Route `ask_received` events to Log Analytics workspace |

## Always-open seams (by design)

| Item | Location | Notes |
|------|----------|-------|
| OTel spans in auth | `app/auth/keycloak.py` | `validate()` is a natural span boundary — instrument in Phase 7 once tracing infra is confirmed |
| OTel spans in AOAI | `app/llm/azure_openai.py` | `ping_azure_openai` and future chat calls |
| `client_metadata` passthrough | `app/api/v1/ask.py` | Currently logged; Phase 3 may use `dashboard_id` for context injection |
| `conversation_id` | `app/models/api.py` | Accepted and validated but not yet stored; Phase 2 DB wires this to a conversations table |
| `/metrics` auth | `app/main.py` | No auth by design — block at ingress in prod |
| `/docs` in prod | `app/config.py` `expose_docs` | Disabled when `environment=prod`; keep `/openapi.json` gated if needed |
