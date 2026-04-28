from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class UserContext(BaseModel):
    """Validated, decoded identity extracted from a Keycloak JWT."""

    user_id: str = Field(description="Subject claim (sub)")
    tenant_id: str = Field(description="Tenant identifier from configured claim")
    email: str | None = Field(default=None, description="Email claim (optional)")
    roles: list[str] = Field(default_factory=list, description="realm_access.roles")
    token_jti: str | None = Field(default=None, description="JWT ID — useful for audit correlation")
    token_expires_at: datetime = Field(description="Expiry timestamp from exp claim")
