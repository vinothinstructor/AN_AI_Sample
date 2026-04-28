"""RSA keypair, JWKS builder, and JWT token factory for tests."""
from __future__ import annotations

import time
import uuid
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jose import jwt

# ── Shared test constants ─────────────────────────────────────────────────────
TEST_ISSUER = "https://keycloak.test/realms/test"
TEST_AUDIENCE = "analytics-ai"
TEST_KID = "test-key-1"

def generate_rsa_keypair() -> tuple[rsa.RSAPrivateKey, rsa.RSAPublicKey]:
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    return private_key, private_key.public_key()


def private_key_to_pem(private_key: rsa.RSAPrivateKey) -> str:
    return private_key.private_bytes(
        encoding=serialization.Encoding.PEM,
        format=serialization.PrivateFormat.TraditionalOpenSSL,
        encryption_algorithm=serialization.NoEncryption(),
    ).decode()


def public_key_to_jwk(public_key: rsa.RSAPublicKey, kid: str = "test-key-1") -> dict[str, Any]:
    """Convert RSA public key to JWK dict."""
    from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers
    import base64

    pub_numbers: RSAPublicNumbers = public_key.public_numbers()  # type: ignore[attr-defined]

    def _int_to_base64url(n: int) -> str:
        byte_length = (n.bit_length() + 7) // 8
        n_bytes = n.to_bytes(byte_length, "big")
        return base64.urlsafe_b64encode(n_bytes).rstrip(b"=").decode()

    return {
        "kty": "RSA",
        "use": "sig",
        "alg": "RS256",
        "kid": kid,
        "n": _int_to_base64url(pub_numbers.n),
        "e": _int_to_base64url(pub_numbers.e),
    }


def build_jwks(
    *public_keys: tuple[rsa.RSAPublicKey, str],
) -> dict[str, list[dict[str, Any]]]:
    """Build a JWKS document from (public_key, kid) pairs."""
    return {"keys": [public_key_to_jwk(pk, kid) for pk, kid in public_keys]}


def make_token(
    private_key: rsa.RSAPrivateKey,
    kid: str = "test-key-1",
    issuer: str = "https://keycloak.test/realms/test",
    audience: str = "analytics-ai",
    subject: str = "user-123",
    tenant_id: str = "tenant-abc",
    email: str | None = "user@example.com",
    roles: list[str] | None = None,
    extra_claims: dict[str, Any] | None = None,
    exp_offset: int = 3600,
    nbf_offset: int = 0,
    jti: str | None = None,
) -> str:
    now = int(time.time())
    claims: dict[str, Any] = {
        "iss": issuer,
        "aud": audience,
        "sub": subject,
        "tenant_id": tenant_id,
        "iat": now,
        "nbf": now + nbf_offset,
        "exp": now + exp_offset,
        "jti": jti or str(uuid.uuid4()),
        "realm_access": {"roles": roles or []},
    }
    if email is not None:
        claims["email"] = email
    if extra_claims:
        claims.update(extra_claims)

    private_pem = private_key_to_pem(private_key)
    return jwt.encode(claims, private_pem, algorithm="RS256", headers={"kid": kid})


# Initialise module-level keypair after all functions are defined
_PRIVATE_KEY, _PUBLIC_KEY = generate_rsa_keypair()
_JWKS = build_jwks((_PUBLIC_KEY, TEST_KID))
