from __future__ import annotations

import asyncio
import hashlib
from pathlib import Path
from typing import Any

import structlog
import yaml
from openai import AsyncAzureOpenAI
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.rag.embeddings import compute_source_hash, embed_batch
from app.rag.errors import MetadataValidationError, SeedError
from app.rag.repository import (
    count_active_metadata,
    deactivate_missing_columns,
    deactivate_missing_examples,
    deactivate_missing_tables,
    upsert_column,
    upsert_example,
    upsert_table,
    update_column_embedding,
    update_example_embedding,
)
from app.rag.schemas import (
    ExamplesFileSchema,
    SyncReport,
    TablesFileSchema,
)

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)


def _load_yaml(path: Path) -> Any:
    try:
        with path.open() as f:
            return yaml.safe_load(f)
    except Exception as exc:
        raise SeedError(f"Failed to read {path}: {exc}") from exc


def load_tables_file(path: Path) -> TablesFileSchema:
    raw = _load_yaml(path)
    try:
        return TablesFileSchema.model_validate(raw)
    except ValidationError as exc:
        raise MetadataValidationError(str(exc), path=str(path)) from exc


def load_examples_file(path: Path) -> ExamplesFileSchema:
    raw = _load_yaml(path)
    try:
        return ExamplesFileSchema.model_validate(raw)
    except ValidationError as exc:
        raise MetadataValidationError(str(exc), path=str(path)) from exc


def _column_source_text(table_name: str, col_schema: Any) -> str:
    """Deterministic text that the column embedding is computed from."""
    parts = [
        f"table: {table_name}",
        f"column: {col_schema.column_name}",
        f"type: {col_schema.data_type}",
        f"description: {col_schema.description}",
    ]
    if col_schema.synonyms:
        parts.append(f"synonyms: {', '.join(col_schema.synonyms)}")
    if col_schema.sample_values:
        parts.append(f"samples: {', '.join(col_schema.sample_values)}")
    return " | ".join(parts)


def _example_source_text(ex_schema: Any) -> str:
    return f"question: {ex_schema.nl_prompt} | sql: {ex_schema.sql}"


async def sync_metadata_from_yaml(
    session: AsyncSession,
    tables_path: Path,
    examples_path: Path,
    embed_client: AsyncAzureOpenAI | None,
    settings: Settings,
    *,
    dry_run: bool = False,
    prune: bool = True,
    embed_batch_size: int = 64,
) -> SyncReport:
    """
    Synchronise the metadata DB from YAML source-of-truth files.

    - Upserts all tables/columns/examples found in the YAML.
    - Deactivates rows absent from YAML if prune=True.
    - Computes / refreshes embeddings for rows whose source text has changed.
    - dry_run=True runs all validation but skips DB writes and embedding calls.
    """
    report = SyncReport(dry_run=dry_run)

    # ── Load and validate YAML ────────────────────────────────────────────────
    try:
        tables_file = load_tables_file(tables_path)
        examples_file = load_examples_file(examples_path)
    except (MetadataValidationError, SeedError) as exc:
        report.errors.append(str(exc))
        return report

    logger.info(
        "seed_sync_started",
        tables=len(tables_file.tables),
        examples=len(examples_file.examples),
        dry_run=dry_run,
        prune=prune,
    )

    if dry_run:
        logger.info("seed_dry_run_complete", report=report.model_dump())
        return report

    # ── Tables and columns ────────────────────────────────────────────────────
    present_table_fqns: set[tuple[str, str]] = set()
    column_embed_queue: list[tuple[int, str, str]] = []  # (col_id, source_text, col key)

    for table_schema in tables_file.tables:
        try:
            meta_table = await upsert_table(session, table_schema)
            report.tables_upserted += 1
            present_table_fqns.add((table_schema.schema_name, table_schema.table_name))

            present_col_names: set[str] = set()
            for col_schema in table_schema.columns:
                meta_col = await upsert_column(session, meta_table.id, col_schema)
                report.columns_upserted += 1
                present_col_names.add(col_schema.column_name)

                source_text = _column_source_text(table_schema.table_name, col_schema)
                source_hash = compute_source_hash(source_text)
                if meta_col.embedding_source_hash != source_hash:
                    column_embed_queue.append((meta_col.id, source_text, source_hash))

            if prune:
                deactivated = await deactivate_missing_columns(
                    session, meta_table.id, present_col_names
                )
                report.columns_deactivated += deactivated

        except Exception as exc:
            fqn = f"{table_schema.schema_name}.{table_schema.table_name}"
            logger.warning("seed_table_error", fqn=fqn, error=str(exc))
            report.errors.append(f"table {fqn}: {exc}")

    if prune:
        report.tables_deactivated += await deactivate_missing_tables(
            session, present_table_fqns
        )

    # ── Examples ──────────────────────────────────────────────────────────────
    present_prompts: set[str] = set()
    example_embed_queue: list[tuple[int, str, str]] = []

    for ex_schema in examples_file.examples:
        try:
            meta_ex = await upsert_example(session, ex_schema)
            report.examples_upserted += 1
            present_prompts.add(ex_schema.nl_prompt)

            source_text = _example_source_text(ex_schema)
            source_hash = compute_source_hash(source_text)
            if meta_ex.embedding_source_hash != source_hash:
                example_embed_queue.append((meta_ex.id, source_text, source_hash))

        except Exception as exc:
            prompt_snippet = ex_schema.nl_prompt[:60]
            logger.warning("seed_example_error", prompt=prompt_snippet, error=str(exc))
            report.errors.append(f"example '{prompt_snippet}': {exc}")

    if prune:
        report.examples_deactivated += await deactivate_missing_examples(
            session, present_prompts
        )

    # ── Flush upserts before embedding ───────────────────────────────────────
    await session.flush()

    # ── Embeddings ────────────────────────────────────────────────────────────
    if embed_client is None:
        skipped = len(column_embed_queue) + len(example_embed_queue)
        report.embeddings_skipped += skipped
        logger.info("seed_embeddings_skipped_no_client", skipped=skipped)
    else:
        # Columns
        for i in range(0, len(column_embed_queue), embed_batch_size):
            batch = column_embed_queue[i : i + embed_batch_size]
            ids, texts, hashes = zip(*batch)
            try:
                vecs = await embed_batch(embed_client, list(texts), settings)
                for col_id, vec, source_hash in zip(ids, vecs, hashes):
                    await update_column_embedding(session, col_id, vec, source_hash)
                report.embeddings_computed += len(batch)
            except Exception as exc:
                logger.warning("seed_column_embed_error", batch_start=i, error=str(exc))
                report.errors.append(f"column embed batch {i}: {exc}")
                report.embeddings_skipped += len(batch)

        # Examples
        for i in range(0, len(example_embed_queue), embed_batch_size):
            batch = example_embed_queue[i : i + embed_batch_size]
            ids, texts, hashes = zip(*batch)
            try:
                vecs = await embed_batch(embed_client, list(texts), settings)
                for ex_id, vec, source_hash in zip(ids, vecs, hashes):
                    await update_example_embedding(session, ex_id, vec, source_hash)
                report.embeddings_computed += len(batch)
            except Exception as exc:
                logger.warning("seed_example_embed_error", batch_start=i, error=str(exc))
                report.errors.append(f"example embed batch {i}: {exc}")
                report.embeddings_skipped += len(batch)

    await session.commit()

    logger.info("seed_sync_complete", **report.model_dump())
    return report
