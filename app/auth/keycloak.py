from __future__ import annotations

import asyncio
import time
from datetime import UTC, datetime
from typing import Any

import httpx
import structlog
from jose import ExpiredSignatureError, JWTError, jwk, jwt
from jose.exceptions import JWTClaimsError

from app.auth.errors import (
    AuthError,
    ExpiredTokenError,
    InvalidAudienceError,
    InvalidIssuerError,
    InvalidSignatureError,
    InvalidTokenError,
    JWKSUnavailableError,
    MissingClaimError,
)
from app.auth.models import UserContext
from app.observability.metrics import AUTH_FAILURES, JWKS_REFRESH

logger: structlog.stdlib.BoundLogger = structlog.get_logger(__name__)

_MAX_TOKEN_BYTES = 8 * 1024  # 8 KB


class KeycloakValidator:
    """Validates Keycloak-issued RS256 JWTs with JWKS caching."""

    def __init__(
        self,
        jwks_uri: str,
        issuer: str,
        audience: str,
        tenant_claim: str = "tenant_id",
        jwks_cache_ttl_seconds: int = 3600,
        jwks_fetch_timeout_seconds: int = 5,
        clock_skew_seconds: int = 30,
    ) -> None:
        self._jwks_uri = jwks_uri
        self._issuer = issuer
        self._audience = audience
        self._tenant_claim = tenant_claim
        self._ttl = jwks_cache_ttl_seconds
        self._fetch_timeout = jwks_fetch_timeout_seconds
        self._clock_skew = clock_skew_seconds

        self._jwks: dict[str, Any] | None = None  # raw JWKS document
        self._jwks_fetched_at: float = 0.0
        self._lock = asyncio.Lock()

    # ── JWKS management ───────────────────────────────────────────────────────

    async def warm_jwks(self) -> None:
        """Pre-fetch JWKS on startup. Logs a warning but does not raise."""
        try:
            await self._fetch_and_cache_jwks()
            logger.info("keycloak_jwks_warmed", jwks_uri=self._jwks_uri)
        except Exception as exc:
            logger.warning("keycloak_jwks_warm_failed", error=str(exc))

    def _is_cache_stale(self) -> bool:
        return (time.monotonic() - self._jwks_fetched_at) > self._ttl

    async def _fetch_and_cache_jwks(self) -> None:
        """Fetch JWKS from Keycloak and update the in-memory cache."""
        try:
            async with httpx.AsyncClient(timeout=self._fetch_timeout) as client:
                resp = await client.get(self._jwks_uri)
                resp.raise_for_status()
                self._jwks = resp.json()
                self._jwks_fetched_at = time.monotonic()
                JWKS_REFRESH.labels(outcome="success").inc()
        except Exception as exc:
            JWKS_REFRESH.labels(outcome="failure").inc()
            raise JWKSUnavailableError(f"Failed to fetch JWKS: {exc}") from exc

    async def _get_jwks(self, force_refresh: bool = False) -> dict[str, Any]:
        """Return cached JWKS, refreshing in background if stale or forced."""
        if self._jwks is None or force_refresh:
            async with self._lock:
                # Double-check under lock — another coroutine may have fetched already.
                if self._jwks is None or force_refresh:
                    await self._fetch_and_cache_jwks()
        elif self._is_cache_stale() and not self._lock.locked():
            # Stale-while-revalidate: return current value, refresh in background.
            asyncio.ensure_future(self._background_refresh())
        return self._jwks  # type: ignore[return-value]

    async def _background_refresh(self) -> None:
        async with self._lock:
            if self._is_cache_stale():
                try:
                    await self._fetch_and_cache_jwks()
                except Exception as exc:
                    logger.warning("keycloak_jwks_background_refresh_failed", error=str(exc))

    # ── Validation ────────────────────────────────────────────────────────────

    async def validate(self, token: str) -> UserContext:
        """Validate a raw Bearer token string and return a UserContext."""
        if len(token.encode()) > _MAX_TOKEN_BYTES:
            raise InvalidTokenError("Token exceeds maximum allowed size")

        safe_prefix = token[:8]
        log = logger.bind(token_prefix=safe_prefix)

        try:
            return await self._validate_with_jwks(token, force_refresh=False)
        except InvalidSignatureError:
            log.info("keycloak_signature_fail_refreshing_jwks")
            try:
                return await self._validate_with_jwks(token, force_refresh=True)
            except InvalidSignatureError:
                AUTH_FAILURES.labels(reason="invalid_signature").inc()
                raise
        except AuthError as exc:
            AUTH_FAILURES.labels(reason=exc.reason).inc()
            raise

    async def _validate_with_jwks(self, token: str, force_refresh: bool) -> UserContext:
        jwks_doc = await self._get_jwks(force_refresh=force_refresh)

        try:
            # Decode header only (no verification) to get the kid
            header = jwt.get_unverified_header(token)
        except JWTError as exc:
            raise InvalidTokenError(f"Cannot decode token header: {exc}") from exc

        kid = header.get("kid")
        alg = header.get("alg", "RS256")
        if alg != "RS256":
            raise InvalidTokenError(f"Unsupported algorithm: {alg!r}")

        # Find the matching key in JWKS
        key_data = self._find_key(jwks_doc, kid)
        if key_data is None:
            if not force_refresh:
                raise InvalidSignatureError("Key ID not found in JWKS")
            raise JWKSUnavailableError("Key ID not found even after JWKS refresh")

        try:
            public_key = jwk.construct(key_data)
        except Exception as exc:
            raise InvalidSignatureError(f"Cannot construct public key: {exc}") from exc

        try:
            claims: dict[str, Any] = jwt.decode(
                token,
                public_key,
                algorithms=["RS256"],
                audience=self._audience,
                issuer=self._issuer,
                options={
                    "leeway": self._clock_skew,
                    "verify_exp": True,
                    "verify_nbf": True,
                    "verify_iat": True,
                    "verify_aud": True,
                    "verify_iss": True,
                },
            )
        except ExpiredSignatureError as exc:
            raise ExpiredTokenError() from exc
        except JWTClaimsError as exc:
            msg = str(exc).lower()
            if "audience" in msg:
                raise InvalidAudienceError() from exc
            if "issuer" in msg:
                raise InvalidIssuerError() from exc
            raise InvalidTokenError(str(exc)) from exc
        except JWTError as exc:
            msg = str(exc).lower()
            if "signature" in msg:
                raise InvalidSignatureError() from exc
            raise InvalidTokenError(str(exc)) from exc

        # Validate typ claim if present
        typ = claims.get("typ")
        if typ is not None and typ not in ("Bearer", "JWT"):
            raise InvalidTokenError(f"Unexpected token type: {typ!r}")

        return self._build_user_context(claims)

    @staticmethod
    def _find_key(jwks: dict[str, Any], kid: str | None) -> dict[str, Any] | None:
        keys: list[dict[str, Any]] = jwks.get("keys", [])
        if kid:
            for k in keys:
                if k.get("kid") == kid:
                    return k
        # Fallback: use first key if only one
        return keys[0] if len(keys) == 1 else None

    def _build_user_context(self, claims: dict[str, Any]) -> UserContext:
        sub = claims.get("sub")
        if not sub:
            raise MissingClaimError("sub")

        tenant_id = claims.get(self._tenant_claim)
        if not tenant_id:
            raise MissingClaimError(self._tenant_claim)

        exp_ts: int = claims["exp"]
        expires_at = datetime.fromtimestamp(exp_ts, tz=UTC)

        realm_access: dict[str, Any] = claims.get("realm_access", {})
        roles: list[str] = realm_access.get("roles", [])

        jti = claims.get("jti")
        logger.debug("keycloak_token_validated", jti=jti, user_id=sub, tenant_id=tenant_id)

        return UserContext(
            user_id=sub,
            tenant_id=str(tenant_id),
            email=claims.get("email"),
            roles=roles,
            token_jti=jti,
            token_expires_at=expires_at,
        )
