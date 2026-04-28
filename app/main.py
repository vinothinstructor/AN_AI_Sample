from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from prometheus_client import make_asgi_app
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response
from starlette.types import ASGIApp

from app.api.errors import register_exception_handlers
from app.api.v1 import ask, health
from app.config import Settings, get_settings
from app.logging_config import configure_logging
from app.middleware.access_log import AccessLogMiddleware
from app.middleware.request_id import RequestIDMiddleware
from app.observability.tracing import setup_tracing, shutdown_tracing

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)


# ── Security headers middleware ───────────────────────────────────────────────


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    def __init__(self, app: ASGIApp, is_local: bool = True) -> None:
        super().__init__(app)
        self._is_local = is_local

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        if not self._is_local:
            response.headers["Strict-Transport-Security"] = (
                "max-age=63072000; includeSubDomains; preload"
            )
        return response


# ── Lifespan ─────────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()

    configure_logging(settings)
    logger.info("app_starting", environment=settings.environment)

    # OpenTelemetry
    setup_tracing(
        service_name=settings.otel_service_name,
        otlp_endpoint=settings.otel_exporter_otlp_endpoint,
        enabled=settings.tracing_enabled,
    )

    # Keycloak validator
    from app.auth.keycloak import KeycloakValidator

    validator = KeycloakValidator(
        jwks_uri=settings.keycloak_jwks_uri,
        issuer=settings.keycloak_issuer,
        audience=settings.keycloak_audience,
        tenant_claim=settings.keycloak_tenant_claim,
        jwks_cache_ttl_seconds=settings.keycloak_jwks_cache_ttl_seconds,
        clock_skew_seconds=settings.keycloak_clock_skew_seconds,
    )
    app.state.keycloak_validator = validator
    await validator.warm_jwks()

    # Azure OpenAI async client
    app.state.aoai_client = None
    if settings.azure_openai_endpoint:
        try:
            from app.llm.azure_openai import get_async_azure_openai_client, ping_azure_openai

            client = get_async_azure_openai_client(
                endpoint=settings.azure_openai_endpoint,
                api_version=settings.azure_openai_api_version,
                api_key=settings.azure_openai_api_key,
                use_managed_identity=settings.azure_openai_use_managed_identity,
                timeout=settings.azure_openai_timeout_seconds,
                max_retries=settings.azure_openai_max_retries,
            )
            app.state.aoai_client = client

            ok, latency = await ping_azure_openai(client)
            if ok:
                logger.info("aoai_ping_ok", latency_ms=latency)
            else:
                logger.warning("aoai_ping_failed_at_startup")
        except Exception as exc:
            logger.warning("aoai_client_init_failed", error=str(exc))
    else:
        logger.info("aoai_not_configured", note="ANALYTICS_AI_AZURE_OPENAI_ENDPOINT not set")

    # Warehouse DB engine (Phase 3)
    app.state.warehouse_db_engine = None
    if settings.warehouse_db_url:
        try:
            from app.sql.database import create_warehouse_db_engine

            warehouse_engine = create_warehouse_db_engine(settings)
            app.state.warehouse_db_engine = warehouse_engine
        except Exception as exc:
            logger.warning("warehouse_db_engine_init_failed", error=str(exc))
    else:
        logger.info(
            "warehouse_db_not_configured", note="ANALYTICS_AI_WAREHOUSE_DB_URL not set"
        )

    # Metadata DB engine (Phase 2)
    app.state.metadata_db_engine = None
    if settings.metadata_db_url:
        try:
            from app.rag.database import create_metadata_db_engine

            metadata_engine = create_metadata_db_engine(settings)
            app.state.metadata_db_engine = metadata_engine
        except Exception as exc:
            logger.warning("metadata_db_engine_init_failed", error=str(exc))
    else:
        logger.info(
            "metadata_db_not_configured", note="ANALYTICS_AI_METADATA_DB_URL not set"
        )

    app.state.startup_complete = True
    logger.info("app_ready")

    yield

    # ── Shutdown ──────────────────────────────────────────────────────────────
    logger.info("app_shutting_down")
    if app.state.aoai_client is not None:
        with contextlib.suppress(Exception):
            await app.state.aoai_client.close()

    if app.state.warehouse_db_engine is not None:
        with contextlib.suppress(Exception):
            await app.state.warehouse_db_engine.dispose()

    if app.state.metadata_db_engine is not None:
        with contextlib.suppress(Exception):
            await app.state.metadata_db_engine.dispose()

    shutdown_tracing()
    logger.info("app_stopped")


# ── App factory ───────────────────────────────────────────────────────────────


def create_app(settings: Settings | None = None) -> FastAPI:
    if settings is None:
        settings = get_settings()

    app = FastAPI(
        title="Analytics AI Backend",
        version=settings.api_version,
        description=(
            "AI-powered analytics query service. "
            "Phase 1: skeleton with auth, health, and stub ask endpoint."
        ),
        openapi_tags=[
            {"name": "health", "description": "Liveness and readiness probes"},
            {"name": "ask", "description": "Natural-language analytics query endpoint"},
        ],
        docs_url="/docs" if settings.docs_enabled else None,
        redoc_url="/redoc" if settings.docs_enabled else None,
        lifespan=lifespan,
    )

    # Middleware — order: outer → inner (last added = innermost)
    app.add_middleware(AccessLogMiddleware)
    app.add_middleware(RequestIDMiddleware)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_allowed_origins,
        allow_origin_regex=settings.cors_allowed_origin_regex,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)
    app.add_middleware(SecurityHeadersMiddleware, is_local=settings.is_local)

    # Exception handlers
    register_exception_handlers(app)

    # Routers
    app.include_router(health.router)
    app.include_router(ask.router)

    # Prometheus /metrics (no auth — block at ingress in prod)
    metrics_app = make_asgi_app()
    app.mount("/metrics", metrics_app)

    return app


app = create_app()
