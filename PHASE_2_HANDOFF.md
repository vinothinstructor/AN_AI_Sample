# Phase 2 Handoff — Metadata Store

## What was built

Phase 2 adds the metadata store layer that the AI query engine (Phase 3+) will use to retrieve relevant schema context and few-shot SQL examples at query time.

### Components

| Path | Purpose |
|------|---------|
| `app/rag/models.py` | SQLAlchemy 2.0 ORM: `MetaTable`, `MetaColumn`, `MetaExample` with pgvector `Vector(1536)` columns |
| `app/rag/database.py` | Engine factory and session helpers for the **metadata DB only** (never warehouse) |
| `app/rag/repository.py` | Upsert / deactivate / update-embedding functions per entity |
| `app/rag/embeddings.py` | `embed_text` / `embed_batch` with tenacity retry, rate-limit handling, L2-normalisation |
| `app/rag/retrieval.py` | `retrieve_relevant_columns`, `retrieve_relevant_examples`, `retrieve_context` |
| `app/rag/seed.py` | `sync_metadata_from_yaml` — idempotent YAML→DB sync with hash-based re-embed detection |
| `app/rag/schemas.py` | Pydantic v2 validation schemas for YAML files + retrieval output models |
| `app/rag/errors.py` | Typed exception hierarchy: `RagError` → `MetadataDBError`, `EmbeddingError`, etc. |
| `app/llm/embeddings.py` | Thin wrapper around `AsyncAzureOpenAI.embeddings.create()` |
| `migrations/` | Alembic setup with dual async/sync env.py |
| `migrations/versions/0001_initial_schema.py` | pgvector extension, 3 tables, HNSW indexes, `set_updated_at()` trigger |
| `metadata/tables.yaml` | Source-of-truth for warehouse table + column metadata |
| `metadata/examples.yaml` | Source-of-truth for NL→SQL few-shot examples |
| `scripts/seed_metadata.py` | CLI: `uv run python scripts/seed_metadata.py [--dry-run] [--no-prune] [--no-embed]` |
| `scripts/reset_metadata_db.py` | Dev-only: drops and recreates schema via Alembic |
| `tests/rag/` | Full testcontainers-based test suite for all RAG components |

### Updated files

- `app/config.py` — metadata DB, embedding, and RAG retrieval settings
- `app/main.py` — lifespan: init/dispose `metadata_db_engine` on `app.state`
- `app/api/v1/health.py` — `/health/ready` now includes `metadata_db` check
- `app/observability/metrics.py` — RAG retrieval, embedding, and metadata DB Prometheus metrics
- `.env.example` — Phase 2 variables documented
- `.github/workflows/ci.yml` — pgvector service container for integration tests

---

## Architecture constraints (critical)

**The metadata DB and warehouse DB are completely separate Postgres instances.** This invariant must be maintained through all future phases:

- Metadata DB URL: `ANALYTICS_AI_METADATA_DB_URL` (postgresql+asyncpg://)
- Warehouse DB URL: TBD Phase 3 (different host, different credentials, different pool)
- Engine objects must never be shared or swapped
- `app.state.metadata_db_engine` is the metadata engine — never use it for warehouse queries

---

## Running locally

### 1. Start a pgvector Postgres

```bash
docker run -d \
  --name metadata-pg \
  -e POSTGRES_USER=postgres \
  -e POSTGRES_PASSWORD=postgres \
  -e POSTGRES_DB=metadata \
  -p 5432:5432 \
  pgvector/pgvector:pg16
```

### 2. Configure .env

```bash
cp .env.example .env
# Set ANALYTICS_AI_METADATA_DB_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/metadata
```

### 3. Run migrations

```bash
uv run alembic upgrade head
```

### 4. Seed metadata

```bash
# With embeddings (requires Azure OpenAI endpoint + key in .env)
uv run python scripts/seed_metadata.py

# Without embeddings (schema only, retrieval won't work until embedded)
uv run python scripts/seed_metadata.py --no-embed

# Dry-run: validate YAML only, no DB writes
uv run python scripts/seed_metadata.py --dry-run
```

### 5. Reset (dev only)

```bash
uv run python scripts/reset_metadata_db.py
```

---

## Adding/editing metadata

All metadata lives in `metadata/tables.yaml` and `metadata/examples.yaml`. These are the source-of-truth — the DB is derived from them.

**Workflow:**

1. Edit `metadata/tables.yaml` or `metadata/examples.yaml`
2. Validate: `uv run python scripts/seed_metadata.py --dry-run`
3. Apply: `uv run python scripts/seed_metadata.py`

The seed script is idempotent — re-running it is always safe. Embeddings are only recomputed when the source text changes (detected by SHA-256 hash).

**Rules for tables.yaml:**
- `schema_name` + `table_name` must be globally unique
- `tenant_scoped: true` means the table has a `tenant_id` column and all queries must filter by it
- `is_filter_required: true` on a column means the retriever always includes it, even if not semantically close to the query

---

## Retrieval behaviour

`retrieve_context(session, query, query_embedding, settings)` does:

1. **Column ANN search** — top-k columns by cosine distance < threshold
2. **Sibling expansion** (if `rag_include_sibling_columns=true`) — all active columns from matched tables
3. **Required-filter injection** — always includes `is_filter_required=true` columns from matched tables
4. **Example ANN search** — top-k examples by cosine distance < threshold
5. Returns `RetrievalContext(tables, examples, query)`

Cosine distance (pgvector `<=>`) is used because embeddings are L2-normalised at write time.

---

## Test suite

```bash
# Unit tests only (no Postgres needed)
uv run pytest tests/ -k "not rag" -v

# Full suite with testcontainers (requires Docker)
uv run pytest -v

# RAG tests only
uv run pytest tests/rag/ -v
```

The RAG test suite starts a `pgvector/pgvector:pg16` Docker container, runs Alembic migrations once per session, and uses savepoint-based rollback for per-test isolation.

---

## What Phase 3 needs

Phase 3 (warehouse query execution) will need to:

1. Add `warehouse_db_url` to `Settings` and create a **separate** engine/session factory
2. Wire `retrieve_context` into the `/api/v1/ask` handler — embed the user's query, retrieve context, build the prompt
3. Call the LLM (Azure OpenAI GPT-4o) with the retrieved context to generate SQL
4. Execute the SQL against the warehouse DB engine (NOT the metadata engine)
5. Return results with `row_count`, `execution_ms`, `sql` in `AskResponse`

The `RetrievalContext` schema is already defined in `app/rag/schemas.py` and is ready to be consumed by the prompt builder.
