from __future__ import annotations

import time

import structlog
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

from app.observability.metrics import HTTP_DURATION, HTTP_REQUESTS

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)


class AccessLogMiddleware(BaseHTTPMiddleware):
    """Emit a single structured log event per HTTP request."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        start = time.perf_counter()
        response = await call_next(request)
        duration_ms = int((time.perf_counter() - start) * 1000)

        # Client IP — prefer X-Forwarded-For (ingress sets it)
        forwarded_for = request.headers.get("X-Forwarded-For")
        client_ip = (
            forwarded_for.split(",")[0].strip()
            if forwarded_for
            else (request.client.host if request.client else "unknown")
        )

        path = request.url.path
        method = request.method
        status_code = response.status_code

        HTTP_REQUESTS.labels(method=method, path=path, status=str(status_code)).inc()
        HTTP_DURATION.labels(method=method, path=path).observe(duration_ms / 1000)

        # User context may have been bound by auth dependency
        ctx = structlog.contextvars.get_contextvars()

        logger.info(
            "http_request",
            method=method,
            path=path,
            status_code=status_code,
            duration_ms=duration_ms,
            user_id=ctx.get("user_id"),
            tenant_id=ctx.get("tenant_id"),
            user_agent=request.headers.get("User-Agent", ""),
            client_ip=client_ip,
        )
        return response
