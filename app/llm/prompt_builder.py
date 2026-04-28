from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import structlog

from app.rag.schemas import RetrievalContext

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

_PROMPTS_DIR = Path(__file__).parent / "prompts"

_SYSTEM_TEMPLATE: str = (_PROMPTS_DIR / "system_sql_generator.txt").read_text()
_USER_TEMPLATE: str = (_PROMPTS_DIR / "user_turn_template.txt").read_text()

# Type alias
ChatMessages = list[dict[str, str]]


# ── Schema context rendering ──────────────────────────────────────────────────


def _render_schema_context(retrieval: RetrievalContext) -> str:
    lines: list[str] = []
    for table in retrieval.tables:
        lines.append(f"### {table.schema_name}.{table.table_name} — {table.business_name}")
        lines.append(f"Description: {table.description}")
        if table.tenant_scoped:
            lines.append("Tenant-scoped: yes (always filter by tenant_id = :tenant_id)")
        lines.append("")
        lines.append("Columns:")
        for col in table.columns:
            flags: list[str] = []
            if col.is_filter_required:
                flags.append("REQUIRED FILTER")
            if col.is_sensitive:
                flags.append("sensitive — avoid returning values if not asked")
            flag_str = f"  [{', '.join(flags)}]" if flags else ""
            synonyms = f"  synonyms: {', '.join(col.synonyms)}" if col.synonyms else ""
            samples = (
                f"  samples: {', '.join(repr(s) for s in col.sample_values[:5])}"
                if col.sample_values
                else ""
            )
            lines.append(
                f"  - {col.column_name} ({col.data_type}): {col.description}{flag_str}"
                f"{synonyms}{samples}"
            )
        lines.append("")
    return "\n".join(lines).strip()


def _render_examples_context(retrieval: RetrievalContext) -> str:
    if not retrieval.examples:
        return "(No examples available)"
    parts: list[str] = []
    for ex in retrieval.examples:
        parts.append(f"Q: {ex.nl_prompt}\nA:\n```sql\n{ex.sql.strip()}\n```")
    return "\n\n".join(parts)


# ── Token counting ────────────────────────────────────────────────────────────


def _count_tokens(text: str) -> int:
    try:
        import tiktoken

        enc = tiktoken.get_encoding("cl100k_base")
        return len(enc.encode(text))
    except Exception:
        # Fallback: rough approximation (4 chars per token)
        return len(text) // 4


# ── Public API ────────────────────────────────────────────────────────────────


def build_sql_generation_prompt(
    user_prompt: str,
    retrieval: RetrievalContext,
    *,
    tenant_id: str,
    warehouse_dialect: str = "postgres",
    now_iso: str | None = None,
    token_budget: int = 12000,
) -> tuple[ChatMessages, int]:
    """
    Construct the system + user messages for SQL generation.

    Returns (messages, total_token_count).
    If the prompt would exceed token_budget, examples are truncated first,
    then sibling (non-required-filter) columns.
    """
    if now_iso is None:
        now_iso = datetime.now(UTC).isoformat(timespec="seconds")

    schema_context = _render_schema_context(retrieval)
    examples_context = _render_examples_context(retrieval)
    system_prompt = _SYSTEM_TEMPLATE.format(now_iso=now_iso)

    user_msg = _USER_TEMPLATE.format(
        schema_context=schema_context,
        examples_context=examples_context,
        now_iso=now_iso,
        warehouse_dialect=warehouse_dialect,
        user_question=user_prompt,
    )

    total_tokens = _count_tokens(system_prompt) + _count_tokens(user_msg)

    # ── Token budget enforcement ──────────────────────────────────────────────
    if total_tokens > token_budget:
        # Step 1: truncate examples one by one (last first)
        trimmed_retrieval = retrieval.model_copy(deep=True)
        while total_tokens > token_budget and trimmed_retrieval.examples:
            trimmed_retrieval.examples.pop()
            examples_context = _render_examples_context(trimmed_retrieval)
            user_msg = _USER_TEMPLATE.format(
                schema_context=schema_context,
                examples_context=examples_context,
                now_iso=now_iso,
                warehouse_dialect=warehouse_dialect,
                user_question=user_prompt,
            )
            total_tokens = _count_tokens(system_prompt) + _count_tokens(user_msg)

        if total_tokens > token_budget:
            # Step 2: trim sibling columns (non-required-filter) from tables
            for table in trimmed_retrieval.tables:
                if total_tokens <= token_budget:
                    break
                table.columns = [c for c in table.columns if c.is_filter_required or c.distance < 0.3]
                schema_context = _render_schema_context(trimmed_retrieval)
                user_msg = _USER_TEMPLATE.format(
                    schema_context=schema_context,
                    examples_context=examples_context,
                    now_iso=now_iso,
                    warehouse_dialect=warehouse_dialect,
                    user_question=user_prompt,
                )
                total_tokens = _count_tokens(system_prompt) + _count_tokens(user_msg)

        logger.warning(
            "llm.prompt_truncated",
            examples_kept=len(trimmed_retrieval.examples),
            tables_kept=len(trimmed_retrieval.tables),
            final_tokens=total_tokens,
            budget=token_budget,
        )

    messages: ChatMessages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_msg},
    ]
    return messages, total_tokens
