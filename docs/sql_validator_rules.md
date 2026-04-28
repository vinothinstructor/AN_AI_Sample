# SQL Validator Rules

The validator (`app/sql/validator.py`) inspects every LLM-generated SQL statement before it reaches the warehouse. Rejection is raised as a typed exception from `app/sql/errors.py`; each rule is documented here with a minimal example.

Rules are evaluated in the order listed. The first failing rule short-circuits the rest.

---

## 1. Statement length — `SqlStatementTooLongError`

Statements longer than **4 000 characters** (including comments) are rejected before parsing.

```sql
-- ✗ rejected: > 4 000 characters
-- xxxxxxxxxxxxxxx....(4001 chars)...
SELECT id FROM public.orders WHERE tenant_id = :tenant_id
```

**Why:** prevents parser DoS and prevents prompt-injection via enormous comments.

---

## 2. Parse error — `SqlParseError`

The statement must be valid SQL that sqlglot can parse in the Postgres dialect.

```sql
-- ✗ rejected
SELECT FROM WHERE
```

---

## 3. Multiple statements — `MultipleStatementsError`

Only a single SQL statement is allowed. Semicolons between statements are rejected.

```sql
-- ✗ rejected
SELECT id FROM public.orders WHERE tenant_id = :tenant_id;
SELECT id FROM public.users WHERE tenant_id = :tenant_id
```

---

## 4. SELECT-only root — `NonSelectStatementError`

The top-level statement must be a `SELECT`. DML and DDL are rejected.

```sql
-- ✗ rejected (each of these)
INSERT INTO public.orders (tenant_id) VALUES (:tenant_id)
UPDATE public.orders SET status = 'x' WHERE tenant_id = :tenant_id
DELETE FROM public.orders WHERE tenant_id = :tenant_id
DROP TABLE public.orders
ALTER TABLE public.orders ADD COLUMN foo TEXT
CREATE TABLE public.foo (id INT)
TRUNCATE public.orders
```

---

## 5. No DML anywhere (including CTEs) — `NonSelectStatementError`

DML hidden inside a CTE is also rejected. The entire AST is walked.

```sql
-- ✗ rejected
WITH deleted AS (
  DELETE FROM public.orders WHERE tenant_id = :tenant_id RETURNING id
)
SELECT id FROM deleted
```

---

## 6. Forbidden functions — `ForbiddenFunctionError`

The following functions may not appear anywhere in the statement:

| Function | Reason |
|---|---|
| `pg_sleep` | timing-based DoS |
| `pg_read_file` | arbitrary file access |
| `pg_ls_dir` | directory listing |
| `pg_terminate_backend` | session kill |
| `pg_cancel_backend` | statement cancel |
| `current_setting` | GUC exfiltration |
| `set_config` | GUC mutation |
| `dblink` | lateral DB escape |
| `copy` | file I/O |
| `lo_import` / `lo_export` | large-object file I/O |

```sql
-- ✗ rejected
SELECT pg_sleep(10), id FROM public.orders WHERE tenant_id = :tenant_id LIMIT 1

-- ✗ rejected
SELECT pg_read_file('/etc/passwd') FROM public.orders WHERE tenant_id = :tenant_id
```

---

## 7. System schemas — `SystemSchemaAccessError`

References to `pg_catalog` or `information_schema` are rejected even if those tables appear in the allow-list.

```sql
-- ✗ rejected
SELECT schemaname FROM pg_catalog.pg_tables

-- ✗ rejected
SELECT table_name FROM information_schema.tables
```

---

## 8. Unqualified table names — `UnqualifiedTableError`

Every table reference must be schema-qualified (`schema.table`).

```sql
-- ✗ rejected — 'orders' has no schema prefix
SELECT id FROM orders WHERE tenant_id = :tenant_id

-- ✓ accepted
SELECT id FROM public.orders WHERE tenant_id = :tenant_id
```

---

## 9. Unauthorized table — `UnauthorizedTableError`

Every table referenced must be present in the `allowed_tables` set configured at startup. Tables discovered by the LLM but not in the metadata registry are rejected.

```sql
-- ✗ rejected — public.secrets is not in the allow-list
SELECT secret FROM public.secrets WHERE tenant_id = :tenant_id
```

---

## 10. Missing tenant filter — `MissingTenantFilterError`

For every table in `tenant_scoped_tables`, the statement must contain a WHERE condition (or JOIN ON condition) of the form:

```
<table_or_alias>.tenant_id = :tenant_id
```

Both qualified (`u.tenant_id = :tenant_id`) and unqualified (`tenant_id = :tenant_id`) forms are accepted.

```sql
-- ✗ rejected — no tenant_id filter
SELECT COUNT(*) FROM public.orders

-- ✗ rejected — wrong parameter name (:org_id instead of :tenant_id)
SELECT id FROM public.orders WHERE tenant_id = :org_id

-- ✓ accepted — filter on table alias
SELECT u.id FROM public.users u WHERE u.tenant_id = :tenant_id

-- ✓ accepted — filter on JOIN ON clause
SELECT u.id, n.id AS notif_id
FROM public.users u
JOIN public.notifications n ON n.user_id = u.id AND n.tenant_id = :tenant_id
WHERE u.tenant_id = :tenant_id
```

---

## 11. Unknown parameter — `UnknownParameterError`

Every `:name` parameter in the statement must appear in `required_params`. Extra parameters that the caller cannot supply are rejected.

```sql
-- ✗ rejected — :date_from is not in required_params
SELECT id FROM public.orders
WHERE tenant_id = :tenant_id AND created_at > :date_from

-- ✓ accepted if required_params = {"tenant_id", "date_from"}
SELECT id FROM public.orders
WHERE tenant_id = :tenant_id AND created_at > :date_from
```

---

## 12. SELECT \* — `SelectStarForbiddenError`

`SELECT *` is forbidden at any depth of the query — top-level, subqueries, and CTEs.

```sql
-- ✗ rejected
SELECT * FROM public.orders WHERE tenant_id = :tenant_id

-- ✗ rejected — star in subquery
SELECT id FROM (
  SELECT * FROM public.orders WHERE tenant_id = :tenant_id
) AS sub
```

---

## 13. LIMIT enforcement

Non-aggregation queries must carry a LIMIT. The validator applies these transforms automatically and records a warning in `ValidatedSql.warnings`.

| Situation | Action |
|---|---|
| No LIMIT on a non-aggregation query | LIMIT `max_limit` injected |
| LIMIT > `max_limit` | LIMIT clamped to `max_limit` |
| Pure aggregation (`COUNT`, `SUM`, etc.) | LIMIT not required, never injected |

```sql
-- Input (no LIMIT)
SELECT id FROM public.orders WHERE tenant_id = :tenant_id
-- Output: LIMIT 10000 appended, warning emitted

-- Input (limit too high)
SELECT id FROM public.orders WHERE tenant_id = :tenant_id LIMIT 99999
-- Output: LIMIT 10000 substituted, warning emitted

-- Input (pure aggregation — exempt)
SELECT COUNT(*) AS cnt FROM public.orders WHERE tenant_id = :tenant_id
-- Output: unchanged, no warning
```

---

## Read-only enforcement layers

The validator is the third of three independent layers that prevent writes to the warehouse:

1. **asyncpg `server_settings`** — `default_transaction_read_only = on` set at connection creation. Even if the validator were bypassed, the DB role rejects writes at the session level.
2. **SQLAlchemy executor** — `SET LOCAL statement_timeout` per query; any long-running read is killed.
3. **sqlglot validator (this document)** — all DML, DDL, and dangerous functions rejected before the statement ever reaches the wire.
