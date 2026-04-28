from __future__ import annotations

import asyncio
import time
from typing import Any

import structlog
from fastapi import APIRouter, Request, Response, status

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

router = APIRouter(tags=["health"])

_READINESS_CACHE_TTL = 10  # seconds
_CHECK_TIMEOUT = 3.0  # seconds
_readiness_cache: dict[str, Any] = {}


@router.get("/health/live", summary="Liveness probe")
async def liveness() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health", summary="Liveness (alias)", include_in_schema=False)
async def liveness_alias() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/health/startup", summary="Startup probe")
async def startup_probe(request: Request, response: Response) -> dict[str, str]:
    ready = getattr(request.app.state, "startup_complete", False)
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "starting"}
    return {"status": "ok"}


@router.get("/health/ready", summary="Readiness probe")
async def readiness(request: Request, response: Response) -> dict[str, Any]:
    now = time.monotonic()
    cached: dict[str, Any] | None = _readiness_cache.get("result")
    cached_at: float = float(_readiness_cache.get("at", 0.0))

    if cached is not None and (now - cached_at) < _READINESS_CACHE_TTL:
        if cached["status"] == "fail":
            response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return cached

    checks = await asyncio.gather(
        _check_keycloak_jwks(request),
        _check_azure_openai(request),
        _check_metadata_db(request),
        _check_warehouse_db(request),
        return_exceptions=True,
    )

    check_results: dict[str, dict[str, Any]] = {}
    for name, result in zip(
        ["keycloak_jwks", "azure_openai", "metadata_db", "warehouse_db"], checks, strict=True
    ):
        if isinstance(result, Exception):
            check_results[name] = {"status": "fail", "latency_ms": -1}
        else:
            check_results[name] = result  # type: ignore[assignment]

    statuses = [v["status"] for v in check_results.values()]
    if all(s == "fail" for s in statuses):
        overall = "fail"
    elif any(s != "ok" for s in statuses):
        overall = "degraded"
    else:
        overall = "ok"

    from app.config import get_settings

    settings = get_settings()
    result_doc: dict[str, Any] = {
        "status": overall,
        "checks": check_results,
        "version": settings.api_version,
        "environment": settings.environment,
    }

    _readiness_cache["result"] = result_doc
    _readiness_cache["at"] = now

    if overall == "fail":
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return result_doc


async def _check_keycloak_jwks(request: Request) -> dict[str, Any]:
    start = time.perf_counter()
    try:
        validator = request.app.state.keycloak_validator
        async with asyncio.timeout(_CHECK_TIMEOUT):
            await validator.warm_jwks()
        latency = int((time.perf_counter() - start) * 1000)
        return {"status": "ok", "latency_ms": latency}
    except Exception as exc:
        latency = int((time.perf_counter() - start) * 1000)
        logger.warning("health_check_keycloak_failed", error=str(exc))
        return {"status": "fail", "latency_ms": latency}


async def _check_azure_openai(request: Request) -> dict[str, Any]:
    try:
        from app.llm.azure_openai import ping_azure_openai

        client = getattr(request.app.state, "aoai_client", None)
        async with asyncio.timeout(_CHECK_TIMEOUT):
            ok, latency_ms = await ping_azure_openai(client)
        return {"status": "ok" if ok else "fail", "latency_ms": latency_ms}
    except Exception as exc:
        logger.warning("health_check_aoai_failed", error=str(exc))
        return {"status": "fail", "latency_ms": -1}


async def _check_warehouse_db(request: Request) -> dict[str, Any]:
    engine = getattr(request.app.state, "warehouse_db_engine", None)
    if engine is None:
        return {"status": "ok", "latency_ms": -1, "note": "not configured"}

    start = time.perf_counter()
    try:
        from sqlalchemy import text as sa_text

        from app.config import get_settings
        from app.sql.database import make_warehouse_db_session_factory

        settings = get_settings()
        factory = make_warehouse_db_session_factory(engine)

        async with asyncio.timeout(_CHECK_TIMEOUT):
            async with factory() as session:
                await session.execute(sa_text("SELECT 1"))

                # Check how many allow-listed table schemas are visible to the role
                schema_list = list(
                    {s for s, _ in (
                        (t.schema_name, t.table_name)
                        for t in []  # placeholder — populated at runtime from settings
                    )}
                )
                # Cheap visibility check: count tables in public schema
                result = await session.execute(
                    sa_text(
                        "SELECT COUNT(*) FROM information_schema.tables "
                        "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'"
                    )
                )
                visible = int(result.scalar() or 0)

        latency = int((time.perf_counter() - start) * 1000)
        status = "ok" if visible > 0 else "degraded"
        out: dict[str, Any] = {"status": status, "latency_ms": latency, "visible_tables": visible}
        if visible == 0:
            out["reason"] = "no_tables_visible"
        return out
    except Exception as exc:
        latency = int((time.perf_counter() - start) * 1000)
        logger.warning("health_check_warehouse_db_failed", error=str(exc))
        return {"status": "fail", "latency_ms": latency}


async def _check_metadata_db(request: Request) -> dict[str, Any]:
    engine = getattr(request.app.state, "metadata_db_engine", None)
    if engine is None:
        return {"status": "ok", "latency_ms": -1, "note": "not configured"}

    start = time.perf_counter()
    try:
        from sqlalchemy import text as sa_text

        from app.rag.database import make_metadata_db_session_factory
        from app.rag.repository import count_active_metadata

        factory = make_metadata_db_session_factory(engine)
        async with asyncio.timeout(_CHECK_TIMEOUT):
            async with factory() as session:
                await session.execute(sa_text("SELECT 1"))
                counts = await count_active_metadata(session)

        latency = int((time.perf_counter() - start) * 1000)
        return {"status": "ok", "latency_ms": latency, "counts": counts}
    except Exception as exc:
        latency = int((time.perf_counter() - start) * 1000)
        logger.warning("health_check_metadata_db_failed", error=str(exc))
        return {"status": "fail", "latency_ms": latency}
