from __future__ import annotations

import sys
from functools import lru_cache
from typing import Literal

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="ANALYTICS_AI_",
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
    )

    # ── Core ────────────────────────────────────────────────────────────────
    environment: Literal["local", "dev", "staging", "prod"] = "local"
    log_level: str = "INFO"
    api_version: str = "0.1.0"
    expose_docs: bool | None = None  # None = auto (True in non-prod, False in prod)

    # ── CORS / Host ──────────────────────────────────────────────────────────
    cors_allowed_origins: list[str] = ["http://localhost:3000", "http://localhost:5173"]
    cors_allowed_origin_regex: str | None = None
    allowed_hosts: list[str] = ["*"]

    # ── Keycloak ─────────────────────────────────────────────────────────────
    keycloak_jwks_uri: str = ""
    keycloak_issuer: str = ""
    keycloak_audience: str = ""
    keycloak_tenant_claim: str = "tenant_id"
    keycloak_jwks_cache_ttl_seconds: int = 3600
    keycloak_clock_skew_seconds: int = 30

    # ── Azure OpenAI ──────────────────────────────────────────────────────────
    azure_openai_endpoint: str = ""
    azure_openai_api_key: str | None = None
    azure_openai_api_version: str = "2024-10-21"
    azure_openai_use_managed_identity: bool = False
    azure_openai_timeout_seconds: int = 30
    azure_openai_max_retries: int = 2

    # ── Azure OpenAI Embeddings ───────────────────────────────────────────────
    # NOTE: Changing the deployment changes the embedding model.
    # If dimension changes from 1536, re-seed ALL rows (embedding columns are fixed-dim).
    azure_openai_embedding_deployment: str = "text-embedding-3-small"
    azure_openai_embedding_dimension: int = 1536

    # ── Metadata DB (Phase 2) ─────────────────────────────────────────────────
    # This is the metadata Postgres instance — separate from the warehouse DB.
    # Must use postgresql+asyncpg:// scheme.
    # Do NOT set this to the warehouse DB URL.
    metadata_db_url: str = ""
    metadata_db_pool_size: int = 5
    metadata_db_max_overflow: int = 10
    metadata_db_pool_recycle_seconds: int = 1800

    # ── RAG Retrieval ─────────────────────────────────────────────────────────
    rag_column_top_k: int = 8
    rag_example_top_k: int = 3
    rag_distance_threshold: float = 0.7
    rag_include_sibling_columns: bool = True

    # ── Warehouse DB (Phase 3) ────────────────────────────────────────────────
    # MUST be a different host from metadata_db_url.
    # MUST use postgresql+asyncpg:// scheme.
    # MUST be a read-only role — only SELECT granted on allowlisted tables.
    warehouse_db_url: str = ""
    warehouse_db_pool_size: int = 3
    warehouse_db_max_overflow: int = 5
    warehouse_db_pool_recycle_seconds: int = 1800
    warehouse_statement_timeout_ms: int = 30000
    warehouse_row_cap: int = 10000

    # ── Warehouse (dialect — fixed to postgres) ───────────────────────────────
    warehouse_dialect: Literal["postgres"] = "postgres"

    # ── Azure OpenAI Chat (Phase 3) ───────────────────────────────────────────
    azure_openai_chat_deployment: str = ""
    azure_openai_chat_temperature: float = 0.0
    azure_openai_chat_max_tokens: int = 800
    azure_openai_chat_timeout_seconds: int = 30

    # ── Chart Planner (Phase 4) ───────────────────────────────────────────────
    azure_openai_chart_planner_deployment: str = ""
    chart_planner_temperature: float = 0.2
    chart_planner_max_tokens: int = 400
    chart_planner_timeout_seconds: int = 15
    chart_summary_max_chars: int = 500
    chart_title_max_chars: int = 120
    chart_planner_sample_rows: int = 10
    chart_pie_max_categories: int = 8
    chart_bar_max_labeled_categories: int = 20

    # ── LLM prompt budget / retry ─────────────────────────────────────────────
    llm_prompt_token_budget: int = 12000
    llm_retry_on_validation_error: bool = True

    # ── Observability ─────────────────────────────────────────────────────────
    otel_exporter_otlp_endpoint: str | None = None
    otel_service_name: str = "analytics-ai-backend"
    otel_enabled: bool | None = None  # None = auto (False locally, True elsewhere)

    # ── Derived helpers ───────────────────────────────────────────────────────
    @property
    def is_local(self) -> bool:
        return self.environment == "local"

    @property
    def docs_enabled(self) -> bool:
        if self.expose_docs is not None:
            return self.expose_docs
        return self.environment != "prod"

    @property
    def tracing_enabled(self) -> bool:
        if self.otel_enabled is not None:
            return self.otel_enabled
        return not self.is_local

    @model_validator(mode="after")
    def _validate_non_local_requirements(self) -> Settings:
        if self.environment == "local":
            return self

        missing: list[str] = []

        for field in ("keycloak_jwks_uri", "keycloak_issuer", "keycloak_audience"):
            if not getattr(self, field):
                missing.append(f"ANALYTICS_AI_{field.upper()}")

        if not self.azure_openai_api_key and not self.azure_openai_use_managed_identity:
            missing.append(
                "ANALYTICS_AI_AZURE_OPENAI_API_KEY or "
                "ANALYTICS_AI_AZURE_OPENAI_USE_MANAGED_IDENTITY=true"
            )

        if missing:
            print(  # noqa: T201
                f"[FATAL] Missing required settings for environment={self.environment!r}:\n"
                + "\n".join(f"  - {m}" for m in missing),
                file=sys.stderr,
            )
            raise ValueError(f"Missing required settings: {missing}")

        return self

    @model_validator(mode="after")
    def _validate_metadata_db(self) -> Settings:
        if not self.metadata_db_url:
            return self  # empty is ok in local (skip validation)

        url = self.metadata_db_url
        if not url.startswith("postgresql+asyncpg://"):
            raise ValueError(
                f"ANALYTICS_AI_METADATA_DB_URL must use postgresql+asyncpg:// scheme, got: {url!r}"
            )

        if self.environment != "local" and "localhost" in url:
            raise ValueError(
                "ANALYTICS_AI_METADATA_DB_URL must not reference localhost in non-local environments"
            )

        return self

    @model_validator(mode="after")
    def _validate_warehouse_db(self) -> Settings:
        if not self.warehouse_db_url:
            return self

        url = self.warehouse_db_url
        if not url.startswith("postgresql+asyncpg://"):
            raise ValueError(
                f"ANALYTICS_AI_WAREHOUSE_DB_URL must use postgresql+asyncpg:// scheme, got: {url!r}"
            )

        if self.environment != "local" and "localhost" in url:
            raise ValueError(
                "ANALYTICS_AI_WAREHOUSE_DB_URL must not reference localhost in non-local environments"
            )

        # Ensure metadata and warehouse don't share a host (defense-in-depth)
        if self.metadata_db_url and self.warehouse_db_url:
            import urllib.parse

            meta_host = urllib.parse.urlparse(self.metadata_db_url).hostname or ""
            wh_host = urllib.parse.urlparse(self.warehouse_db_url).hostname or ""
            if meta_host and wh_host and meta_host == wh_host:
                # Allow localhost for local dev (both DBs can share same host)
                if "localhost" not in meta_host and "127.0.0.1" not in meta_host:
                    raise ValueError(
                        "ANALYTICS_AI_WAREHOUSE_DB_URL and ANALYTICS_AI_METADATA_DB_URL "
                        "must point to different hosts in non-local environments"
                    )

        return self

    @model_validator(mode="after")
    def _validate_embedding_dimension(self) -> Settings:
        if self.azure_openai_embedding_dimension != 1536:
            raise ValueError(
                "ANALYTICS_AI_AZURE_OPENAI_EMBEDDING_DIMENSION must be 1536. "
                "Changing this requires re-embedding all rows in the metadata DB."
            )
        return self


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
