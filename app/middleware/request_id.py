from __future__ import annotations

import uuid

import structlog
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.requests import Request
from starlette.responses import Response

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

_HEADER = "X-Request-ID"


def _is_valid_uuid4(value: str) -> bool:
    try:
        u = uuid.UUID(value, version=4)
        return str(u) == value.lower()
    except ValueError:
        return False


class RequestIDMiddleware(BaseHTTPMiddleware):
    """Read or generate a UUID4 request ID, bind to structlog, echo in response."""

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        structlog.contextvars.clear_contextvars()

        client_id = request.headers.get(_HEADER, "")
        request_id = client_id if client_id and _is_valid_uuid4(client_id) else str(uuid.uuid4())

        request.state.request_id = request_id
        structlog.contextvars.bind_contextvars(request_id=request_id)

        response = await call_next(request)
        response.headers[_HEADER] = request_id
        return response
