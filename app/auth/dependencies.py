from __future__ import annotations

from typing import Annotated, Any

import structlog
from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.auth.errors import AuthError, ExpiredTokenError
from app.auth.models import UserContext

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

_bearer_scheme = HTTPBearer(auto_error=False)


def _auth_error_to_http(exc: AuthError) -> HTTPException:
    """Map auth errors to RFC 6750-compliant 401 responses."""
    if isinstance(exc, ExpiredTokenError):
        www_auth = 'Bearer error="invalid_token", error_description="Token has expired"'
    else:
        www_auth = f'Bearer error="{exc.reason}"'

    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail={"error": exc.reason, "message": exc.detail},
        headers={"WWW-Authenticate": www_auth},
    )


async def get_current_user(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer_scheme)],
) -> UserContext:
    """FastAPI dependency: validates the Bearer token and returns UserContext."""
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail={"error": "missing_token", "message": "Authorization header required"},
            headers={"WWW-Authenticate": "Bearer"},
        )

    from app.auth.keycloak import KeycloakValidator

    validator: KeycloakValidator = request.app.state.keycloak_validator
    try:
        user = await validator.validate(credentials.credentials)
    except AuthError as exc:
        logger.warning(
            "auth_failed",
            reason=exc.reason,
            detail=exc.detail,
        )
        raise _auth_error_to_http(exc) from exc

    # Bind user context to structlog for this request
    structlog.contextvars.bind_contextvars(
        user_id=user.user_id,
        tenant_id=user.tenant_id,
        jti=user.token_jti,
    )
    return user


def require_roles(*roles: str) -> Any:
    """Dependency factory: ensures the authenticated user has all listed roles."""

    async def _check(
        user: Annotated[UserContext, Depends(get_current_user)],
    ) -> UserContext:
        missing = [r for r in roles if r not in user.roles]
        if missing:
            logger.warning(
                "authz_denied",
                user_id=user.user_id,
                required_roles=list(roles),
                missing_roles=missing,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={
                    "error": "forbidden",
                    "message": f"Required roles not present: {missing}",
                },
            )
        return user

    return Depends(_check)
