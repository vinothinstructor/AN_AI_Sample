#!/usr/bin/env python3
"""Seed the metadata DB from YAML source-of-truth files.

Usage:
    uv run python scripts/seed_metadata.py [--dry-run] [--no-prune] [--no-embed]
                                            [--tables PATH] [--examples PATH]
"""
from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

# Ensure project root is on sys.path when run directly
sys.path.insert(0, str(Path(__file__).parent.parent))

import structlog

from app.config import get_settings
from app.llm.azure_openai import get_async_azure_openai_client
from app.logging_config import configure_logging
from app.rag.database import create_metadata_db_engine, get_metadata_db_session
from app.rag.seed import sync_metadata_from_yaml


async def main(
    tables_path: Path,
    examples_path: Path,
    dry_run: bool,
    prune: bool,
    embed: bool,
) -> int:
    configure_logging(level="INFO", as_json=False)
    log: structlog.stdlib.BoundLogger = structlog.get_logger("seed_metadata")

    settings = get_settings()

    if not settings.metadata_db_url:
        log.error("seed_no_db_url", hint="Set ANALYTICS_AI_METADATA_DB_URL")
        return 1

    engine = create_metadata_db_engine(settings)
    embed_client = get_async_azure_openai_client(settings) if embed else None

    try:
        async for session in get_metadata_db_session(engine):
            report = await sync_metadata_from_yaml(
                session=session,
                tables_path=tables_path,
                examples_path=examples_path,
                embed_client=embed_client,
                settings=settings,
                dry_run=dry_run,
                prune=prune,
            )
    finally:
        await engine.dispose()
        if embed_client is not None:
            await embed_client.close()

    if report.has_errors:
        log.error("seed_finished_with_errors", errors=report.errors)
        return 1

    return 0


def _parse_args() -> argparse.Namespace:
    repo_root = Path(__file__).parent.parent
    default_tables = repo_root / "metadata" / "tables.yaml"
    default_examples = repo_root / "metadata" / "examples.yaml"

    p = argparse.ArgumentParser(description="Seed metadata DB from YAML files")
    p.add_argument("--tables", type=Path, default=default_tables)
    p.add_argument("--examples", type=Path, default=default_examples)
    p.add_argument("--dry-run", action="store_true", help="Validate only, no DB writes")
    p.add_argument("--no-prune", action="store_true", help="Do not deactivate missing rows")
    p.add_argument("--no-embed", action="store_true", help="Skip embedding computation")
    return p.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    sys.exit(asyncio.run(main(
        tables_path=args.tables,
        examples_path=args.examples,
        dry_run=args.dry_run,
        prune=not args.no_prune,
        embed=not args.no_embed,
    )))
