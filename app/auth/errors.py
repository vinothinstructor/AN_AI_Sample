from __future__ import annotations


class AuthError(Exception):
    """Base class for all auth errors. Always carries a short reason code."""

    reason: str = "auth_error"

    def __init__(self, detail: str | None = None) -> None:
        self.detail = detail or self.__class__.__doc__ or self.reason
        super().__init__(self.detail)


class InvalidTokenError(AuthError):
    """Token is malformed or cannot be decoded."""

    reason = "invalid_token"


class ExpiredTokenError(AuthError):
    """Token has expired."""

    reason = "token_expired"


class InvalidAudienceError(AuthError):
    """Token audience does not match."""

    reason = "invalid_audience"


class InvalidIssuerError(AuthError):
    """Token issuer does not match."""

    reason = "invalid_issuer"


class InvalidSignatureError(AuthError):
    """Token signature verification failed."""

    reason = "invalid_signature"


class MissingClaimError(AuthError):
    """A required claim is absent from the token."""

    reason = "missing_claim"

    def __init__(self, claim: str) -> None:
        super().__init__(f"Missing required claim: {claim!r}")
        self.claim = claim


class JWKSUnavailableError(AuthError):
    """JWKS endpoint could not be reached."""

    reason = "jwks_unavailable"
