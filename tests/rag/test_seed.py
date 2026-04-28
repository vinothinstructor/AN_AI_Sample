"""Tests for app.rag.seed (uses real DB + mocked embed client)."""
from __future__ import annotations

import math
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.rag.seed import (
    load_examples_file,
    load_tables_file,
    sync_metadata_from_yaml,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
EMBEDDING_DIM = 1536


# ── Helpers ───────────────────────────────────────────────────────────────────


def make_settings(**overrides: object) -> Settings:
    return Settings(
        environment="local",
        metadata_db_url="",
        azure_openai_embedding_dimension=1536,
        **overrides,  # type: ignore[arg-type]
    )


def _make_embed_client(dim: int = EMBEDDING_DIM) -> AsyncMock:
    """Return a mock embed client that returns uniform unit vectors."""
    val = 1.0 / math.sqrt(dim)

    async def fake_create(**kwargs: object) -> MagicMock:
        texts = kwargs.get("input", [])
        data = []
        for i, _ in enumerate(texts):
            obj = MagicMock()
            obj.index = i
            obj.embedding = [val] * dim
            data.append(obj)
        resp = MagicMock()
        resp.data = data
        return resp

    client = AsyncMock()
    client.embeddings.create = fake_create
    return client


# ── YAML loading ──────────────────────────────────────────────────────────────


def test_load_tables_file_valid() -> None:
    result = load_tables_file(FIXTURES_DIR / "tables_sample.yaml")
    assert len(result.tables) == 2
    assert result.tables[0].table_name == "orders"


def test_load_tables_file_missing_raises() -> None:
    from app.rag.errors import SeedError

    with pytest.raises(SeedError, match="Failed to read"):
        load_tables_file(Path("/nonexistent/tables.yaml"))


def test_load_tables_file_invalid_yaml_raises(tmp_path: Path) -> None:
    from app.rag.errors import MetadataValidationError

    bad = tmp_path / "tables.yaml"
    bad.write_text("tables:\n  - schema_name: only_schema_no_table_name\n")
    with pytest.raises(MetadataValidationError):
        load_tables_file(bad)


def test_load_examples_file_valid() -> None:
    result = load_examples_file(FIXTURES_DIR / "examples_sample.yaml")
    assert len(result.examples) == 3


def test_load_examples_file_duplicate_prompt_raises(tmp_path: Path) -> None:
    from app.rag.errors import MetadataValidationError

    bad = tmp_path / "examples.yaml"
    bad.write_text(
        "examples:\n"
        "  - nl_prompt: Same prompt\n    sql: SELECT 1\n"
        "  - nl_prompt: Same prompt\n    sql: SELECT 2\n"
    )
    with pytest.raises(MetadataValidationError):
        load_examples_file(bad)


# ── sync_metadata_from_yaml ───────────────────────────────────────────────────


@pytest.mark.usefixtures("apply_migrations")
class TestSyncMetadataFromYaml:
    async def test_dry_run_skips_db_writes(self, session: AsyncSession) -> None:
        from app.rag.repository import count_active_metadata

        settings = make_settings()
        report = await sync_metadata_from_yaml(
            session=session,
            tables_path=FIXTURES_DIR / "tables_sample.yaml",
            examples_path=FIXTURES_DIR / "examples_sample.yaml",
            embed_client=None,
            settings=settings,
            dry_run=True,
        )
        assert report.dry_run is True
        counts = await count_active_metadata(session)
        assert counts["tables"] == 0  # dry_run — nothing written

    async def test_full_sync_inserts_rows(self, session: AsyncSession) -> None:
        from app.rag.repository import count_active_metadata

        settings = make_settings()
        client = _make_embed_client()

        report = await sync_metadata_from_yaml(
            session=session,
            tables_path=FIXTURES_DIR / "tables_sample.yaml",
            examples_path=FIXTURES_DIR / "examples_sample.yaml",
            embed_client=client,
            settings=settings,
        )
        assert not report.has_errors
        assert report.tables_upserted == 2
        assert report.examples_upserted == 3
        assert report.columns_upserted > 0
        assert report.embeddings_computed > 0

        counts = await count_active_metadata(session)
        assert counts["tables"] == 2
        assert counts["examples"] == 3

    async def test_idempotent_second_run(self, session: AsyncSession) -> None:
        settings = make_settings()
        client = _make_embed_client()

        # First run
        r1 = await sync_metadata_from_yaml(
            session=session,
            tables_path=FIXTURES_DIR / "tables_sample.yaml",
            examples_path=FIXTURES_DIR / "examples_sample.yaml",
            embed_client=client,
            settings=settings,
        )
        # Second run — same data, no re-embed (hash unchanged)
        r2 = await sync_metadata_from_yaml(
            session=session,
            tables_path=FIXTURES_DIR / "tables_sample.yaml",
            examples_path=FIXTURES_DIR / "examples_sample.yaml",
            embed_client=client,
            settings=settings,
        )
        assert not r1.has_errors
        assert not r2.has_errors
        # Second run should skip all embeddings (hash unchanged)
        assert r2.embeddings_computed == 0
        assert r2.embeddings_skipped == 0  # nothing queued because hash matched

    async def test_prune_deactivates_missing_rows(self, session: AsyncSession) -> None:
        from app.rag.repository import count_active_metadata

        settings = make_settings()
        client = _make_embed_client()

        # Seed full sample data
        await sync_metadata_from_yaml(
            session=session,
            tables_path=FIXTURES_DIR / "tables_sample.yaml",
            examples_path=FIXTURES_DIR / "examples_sample.yaml",
            embed_client=client,
            settings=settings,
        )

        # Now seed with a smaller set (one table only)
        import yaml
        import tempfile, os

        minimal = {
            "tables": [
                {
                    "schema_name": "analytics",
                    "table_name": "orders",
                    "business_name": "Orders",
                    "description": "Order records.",
                    "tenant_scoped": True,
                    "columns": [
                        {
                            "column_name": "id",
                            "data_type": "uuid",
                            "description": "PK.",
                        }
                    ],
                }
            ]
        }
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False
        ) as f:
            yaml.dump(minimal, f)
            tmp_path = Path(f.name)

        try:
            report = await sync_metadata_from_yaml(
                session=session,
                tables_path=tmp_path,
                examples_path=FIXTURES_DIR / "examples_sample.yaml",
                embed_client=client,
                settings=settings,
                prune=True,
            )
        finally:
            os.unlink(tmp_path)

        assert not report.has_errors
        assert report.tables_deactivated == 1  # "products" deactivated

    async def test_no_embed_client_skips_embeddings(
        self, session: AsyncSession
    ) -> None:
        settings = make_settings()
        report = await sync_metadata_from_yaml(
            session=session,
            tables_path=FIXTURES_DIR / "tables_sample.yaml",
            examples_path=FIXTURES_DIR / "examples_sample.yaml",
            embed_client=None,
            settings=settings,
        )
        assert not report.has_errors
        assert report.embeddings_skipped > 0
        assert report.embeddings_computed == 0

    async def test_invalid_tables_yaml_returns_error_report(
        self, session: AsyncSession, tmp_path: Path
    ) -> None:
        bad = tmp_path / "tables.yaml"
        bad.write_text("tables:\n  - schema_name: only_schema_no_table_name\n")
        settings = make_settings()
        report = await sync_metadata_from_yaml(
            session=session,
            tables_path=bad,
            examples_path=FIXTURES_DIR / "examples_sample.yaml",
            embed_client=None,
            settings=settings,
        )
        assert report.has_errors
