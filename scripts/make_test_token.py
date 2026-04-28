#!/usr/bin/env python3
"""Generate a test JWT signed with the test RSA keypair.

Usage:
    uv run scripts/make_test_token.py
    uv run scripts/make_test_token.py --subject my-user --tenant my-tenant --roles admin viewer
    uv run scripts/make_test_token.py --exp 7200
"""
from __future__ import annotations

import argparse
import json
import sys
import os

# Allow running from repo root or backend/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from tests.fixtures.keys import (
    TEST_AUDIENCE,
    TEST_ISSUER,
    TEST_KID,
    _PRIVATE_KEY,
    make_token,
)


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate a test JWT for local development")
    parser.add_argument("--subject", default="test-user-001", help="sub claim")
    parser.add_argument("--tenant", default="test-tenant", help="tenant_id claim")
    parser.add_argument("--email", default="dev@example.com", help="email claim")
    parser.add_argument("--roles", nargs="*", default=[], help="Roles to embed in realm_access")
    parser.add_argument("--exp", type=int, default=3600, help="Expiry offset in seconds")
    parser.add_argument("--raw", action="store_true", help="Print only the token, no decoration")
    args = parser.parse_args()

    token = make_token(
        _PRIVATE_KEY,
        kid=TEST_KID,
        issuer=TEST_ISSUER,
        audience=TEST_AUDIENCE,
        subject=args.subject,
        tenant_id=args.tenant,
        email=args.email,
        roles=args.roles,
        exp_offset=args.exp,
    )

    if args.raw:
        print(token)
    else:
        print("=" * 60)
        print("Test JWT (valid against the test JWKS only)")
        print("=" * 60)
        print(f"Issuer:   {TEST_ISSUER}")
        print(f"Audience: {TEST_AUDIENCE}")
        print(f"Subject:  {args.subject}")
        print(f"Tenant:   {args.tenant}")
        print(f"Roles:    {args.roles}")
        print(f"Expires:  in {args.exp}s")
        print()
        print("Token:")
        print(token)
        print()
        print("Usage:")
        print(f'  curl -H "Authorization: Bearer {token[:40]}..." http://localhost:8000/api/v1/ask')


if __name__ == "__main__":
    main()
