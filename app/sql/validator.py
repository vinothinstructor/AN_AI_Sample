from __future__ import annotations

import re

import sqlglot
from sqlglot import exp

from app.sql.errors import (
    ExecutionParameterError,
    ForbiddenFunctionError,
    MissingTenantFilterError,
    MultipleStatementsError,
    NonSelectStatementError,
    SelectStarForbiddenError,
    SqlParseError,
    SqlStatementTooLongError,
    SystemSchemaAccessError,
    UnauthorizedTableError,
    UnknownParameterError,
    UnqualifiedTableError,
)
from app.sql.schemas import QualifiedTableName, ValidatedSql

# ── Constants ─────────────────────────────────────────────────────────────────

_MAX_SQL_LENGTH = 4000

FORBIDDEN_FUNCTIONS: frozenset[str] = frozenset(
    {
        "pg_read_file",
        "pg_ls_dir",
        "dblink",
        "copy",
        "lo_import",
        "lo_export",
        "pg_sleep",
        "pg_terminate_backend",
        "pg_cancel_backend",
        "current_setting",
        "set_config",
    }
)

_SYSTEM_SCHEMAS: frozenset[str] = frozenset({"pg_catalog", "information_schema"})

# DML/DDL node types to reject
_DML_DDL_TYPES = (
    exp.Insert,
    exp.Update,
    exp.Delete,
    exp.Drop,
    exp.Alter,
    exp.Create,
    exp.Merge,
    exp.Truncate,
    exp.Grant,
    exp.Revoke,
)

# Regex to extract :name style placeholders (SQLAlchemy-style)
_PARAM_RE = re.compile(r"(?<![:\w]):([A-Za-z_][A-Za-z0-9_]*)")


# ── Internal helpers ──────────────────────────────────────────────────────────


def _extract_params_regex(sql: str) -> set[str]:
    """Extract parameter names from :name style placeholders."""
    return set(_PARAM_RE.findall(sql))


def _extract_params_ast(statement: exp.Expression) -> set[str]:
    """Extract parameter names from sqlglot AST Placeholder nodes."""
    params: set[str] = set()
    for node in statement.walk():
        if isinstance(node, exp.Placeholder) and node.name:
            params.add(node.name.lower())
        # Some sqlglot versions use Parameter for named params
        elif isinstance(node, exp.Parameter) and hasattr(node, "name") and node.name:
            params.add(str(node.name).lower())
    return params


def _build_alias_map(statement: exp.Expression) -> dict[str, QualifiedTableName]:
    """Build {alias_or_tablename → QualifiedTableName} from all table references."""
    alias_map: dict[str, QualifiedTableName] = {}
    for table in statement.find_all(exp.Table):
        schema = (table.db or "").lower().strip('"')
        name = (table.name or "").lower().strip('"')
        if not name:
            continue
        fqn = QualifiedTableName(schema, name)
        # Prefer the alias if available, fall back to table name
        alias = (table.alias or name).lower().strip('"')
        alias_map[alias] = fqn
        # Also register the bare table name as a lookup key
        if name != alias:
            alias_map[name] = fqn
    return alias_map


def _find_tenant_eq_qualifiers(statement: exp.Expression) -> set[str]:
    """
    Find all table qualifiers (alias or '') that appear in a
    `<qualifier>.tenant_id = :tenant_id` condition in WHERE or JOIN ON.
    Returns a set of qualifier strings (empty string = unqualified column).
    """
    qualifiers: set[str] = set()

    def _scan_condition(node: exp.Expression) -> None:
        for eq_node in node.find_all(exp.EQ):
            left, right = eq_node.this, eq_node.expression

            # Normalise: put Column on left, Placeholder on right
            col: exp.Column | None = None
            ph: exp.Placeholder | exp.Parameter | None = None

            for side_a, side_b in ((left, right), (right, left)):
                if isinstance(side_a, exp.Column) and isinstance(
                    side_b, (exp.Placeholder, exp.Parameter)
                ):
                    col, ph = side_a, side_b  # type: ignore[assignment]
                    break

            if col is None or ph is None:
                continue

            col_name = (col.name or "").lower()
            ph_name = (
                ph.name.lower()
                if isinstance(ph, exp.Placeholder) and ph.name
                else str(ph).lstrip(":").lower()
            )

            if col_name == "tenant_id" and ph_name == "tenant_id":
                qualifier = (col.table or "").lower().strip('"')
                qualifiers.add(qualifier)

    # WHERE clause
    where = statement.find(exp.Where)
    if where:
        _scan_condition(where)

    # JOIN ON conditions
    for join in statement.find_all(exp.Join):
        on = join.args.get("on")
        if on:
            _scan_condition(on)

    return qualifiers


def _is_pure_aggregation(statement: exp.Expression) -> bool:
    """Return True if ALL top-level SELECT projections are aggregate functions."""
    if not isinstance(statement, exp.Select):
        return False  # UNIONs etc. always need LIMIT

    for expr in statement.expressions:
        inner = expr.this if isinstance(expr, exp.Alias) else expr
        if not isinstance(inner, exp.AggFunc):
            return False

    return bool(statement.expressions)


def _check_no_dml_anywhere(statement: exp.Expression) -> None:
    """Walk the full AST. Raise if any DML/DDL node is found (e.g. in CTEs)."""
    for node in statement.walk():
        if isinstance(node, _DML_DDL_TYPES):
            raise NonSelectStatementError(
                f"Disallowed statement type {type(node).__name__} "
                f"found inside the query (e.g., data-modifying CTE)."
            )


def _check_forbidden_functions(statement: exp.Expression) -> None:
    for node in statement.walk():
        name: str | None = None
        if isinstance(node, exp.Anonymous):
            name = (node.name or "").lower()
        elif isinstance(node, exp.Func) and not isinstance(node, exp.AggFunc):
            name = type(node).__name__.lower()
            # Also check node.sql_name if available
            sql_name = getattr(node, "sql_name", "").lower()
            if sql_name in FORBIDDEN_FUNCTIONS:
                raise ForbiddenFunctionError(sql_name)

        if name and name in FORBIDDEN_FUNCTIONS:
            raise ForbiddenFunctionError(name)


# ── Public API ────────────────────────────────────────────────────────────────


def validate_sql(
    sql: str,
    *,
    allowed_tables: set[QualifiedTableName],
    required_params: set[str],
    tenant_scoped_tables: set[QualifiedTableName],
    max_limit: int,
) -> ValidatedSql:
    """
    Validate a SQL string before executing it against the warehouse.

    Raises a SqlValidationError subclass on any policy violation.
    Returns ValidatedSql with possibly-rewritten SQL (LIMIT injection).
    """
    warnings: list[str] = []

    # ── 1. Length check ───────────────────────────────────────────────────────
    if len(sql) > _MAX_SQL_LENGTH:
        raise SqlStatementTooLongError(
            f"SQL exceeds maximum length of {_MAX_SQL_LENGTH} characters ({len(sql)} given)."
        )

    # ── 2. Parse ──────────────────────────────────────────────────────────────
    try:
        # Preprocess: replace :name params with a parseable placeholder form
        # sqlglot Postgres dialect uses $N; replace :name temporarily for parsing
        _param_names_ordered: list[str] = []

        def _replace_param(m: re.Match[str]) -> str:
            _param_names_ordered.append(m.group(1))
            return f"${len(_param_names_ordered)}"

        sql_for_parse = _PARAM_RE.sub(_replace_param, sql)
        statements = sqlglot.parse(sql_for_parse, dialect="postgres", error_level=sqlglot.ErrorLevel.RAISE)
    except sqlglot.errors.ParseError as exc:
        raise SqlParseError(f"SQL failed to parse: {exc}") from exc
    except Exception as exc:
        raise SqlParseError(f"SQL parse error: {exc}") from exc

    # ── 3. Single statement ───────────────────────────────────────────────────
    non_null = [s for s in statements if s is not None]
    if len(non_null) == 0:
        raise SqlParseError("SQL produced no parseable statement.")
    if len(non_null) > 1:
        raise MultipleStatementsError(
            f"Expected exactly 1 SQL statement, got {len(non_null)}."
        )

    statement = non_null[0]

    # ── 4. Top-level must be SELECT / UNION / INTERSECT / EXCEPT ─────────────
    root = statement
    if not isinstance(root, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise NonSelectStatementError(
            f"Only SELECT statements are allowed; got {type(root).__name__}."
        )

    # ── 5. No DML/DDL anywhere (data-modifying CTEs) ─────────────────────────
    _check_no_dml_anywhere(root)

    # ── 6. No forbidden functions ─────────────────────────────────────────────
    _check_forbidden_functions(root)

    # ── 7. No system schemas ──────────────────────────────────────────────────
    for table in root.find_all(exp.Table):
        schema = (table.db or "").lower().strip('"')
        if schema in _SYSTEM_SCHEMAS or schema.startswith("pg_"):
            raise SystemSchemaAccessError(
                f"Access to system schema {schema!r} is not allowed."
            )

    # ── 8. All tables qualified and in allowlist ──────────────────────────────
    tables_referenced: list[QualifiedTableName] = []
    alias_map = _build_alias_map(root)

    for table in root.find_all(exp.Table):
        schema = (table.db or "").lower().strip('"')
        name = (table.name or "").lower().strip('"')
        if not name:
            continue

        if not schema:
            raise UnqualifiedTableError(
                f"Table {name!r} is not schema-qualified. Use schema.table format."
            )

        fqn = QualifiedTableName(schema, name)
        if fqn not in allowed_tables:
            raise UnauthorizedTableError(
                f"Table {schema}.{name} is not in the allowed table list."
            )
        if fqn not in tables_referenced:
            tables_referenced.append(fqn)

    # ── 9. Tenant filter enforcement ──────────────────────────────────────────
    referenced_scoped = {fqn for fqn in tables_referenced if fqn in tenant_scoped_tables}

    if referenced_scoped:
        tenant_eq_qualifiers = _find_tenant_eq_qualifiers(root)

        # Map qualifiers back to FQNs
        filtered_fqns: set[QualifiedTableName] = set()
        for qualifier in tenant_eq_qualifiers:
            if qualifier:
                resolved = alias_map.get(qualifier)
                if resolved:
                    filtered_fqns.add(resolved)
            else:
                # Unqualified: accept only when it unambiguously refers to the one scoped table
                if len(referenced_scoped) == 1:
                    filtered_fqns.update(referenced_scoped)

        for fqn in referenced_scoped:
            if fqn not in filtered_fqns:
                raise MissingTenantFilterError(
                    f"Table {fqn} requires a tenant_id = :tenant_id filter "
                    f"but none was found in WHERE or JOIN ON conditions."
                )

    # ── 10. Parameter allowlist ───────────────────────────────────────────────
    # Combine AST-based + regex-based param extraction (belt and braces)
    params_in_sql = _extract_params_regex(sql)
    params_in_sql |= {p.lower() for p in _extract_params_ast(root)}

    unknown = params_in_sql - {p.lower() for p in required_params}
    if unknown:
        raise UnknownParameterError(
            f"Unknown parameters in SQL: {sorted(unknown)}. "
            f"Allowed parameters: {sorted(required_params)}."
        )

    # ── 11. SELECT * forbidden ────────────────────────────────────────────────
    for select_node in root.find_all(exp.Select):
        for expr in select_node.expressions:
            inner = expr.this if isinstance(expr, exp.Alias) else expr
            if isinstance(inner, exp.Star):
                raise SelectStarForbiddenError(
                    "SELECT * is not allowed. Enumerate columns explicitly."
                )

    # ── 12. LIMIT enforcement ─────────────────────────────────────────────────
    # Unwrap to the main SELECT for aggregation check
    main_select = root if isinstance(root, exp.Select) else root.find(exp.Select)
    is_aggregation = main_select is not None and _is_pure_aggregation(main_select)

    if not is_aggregation:
        existing_limit: exp.Expression | None = root.args.get("limit")
        if existing_limit is None:
            # Inject LIMIT
            root = root.limit(max_limit)
            warnings.append(f"No LIMIT clause found; auto-injected LIMIT {max_limit}.")
        else:
            limit_val = existing_limit.this
            try:
                limit_num = int(limit_val)
                if limit_num > max_limit:
                    root = root.limit(max_limit)
                    warnings.append(
                        f"LIMIT {limit_num} exceeds maximum {max_limit}; rewritten to {max_limit}."
                    )
            except (TypeError, ValueError):
                pass  # dynamic LIMIT expression — leave as-is

    # ── Produce final SQL ─────────────────────────────────────────────────────
    # Generate back from AST, then restore :name style params
    final_sql_ast = root.sql(dialect="postgres")

    # Replace $N back to :name using the captured order
    if _param_names_ordered:
        for idx, pname in enumerate(_param_names_ordered, 1):
            final_sql_ast = final_sql_ast.replace(f"${idx}", f":{pname}", 1)

    return ValidatedSql(
        sql=final_sql_ast,
        tables_referenced=tables_referenced,
        parameters_used=sorted(params_in_sql),
        has_aggregation=is_aggregation,
        warnings=warnings,
    )
