"""Stateless Supabase JWT verification (AT-001, ADR-047).

The backend never calls Supabase: it verifies signature, issuer,
audience, and expiry locally and derives the tenant identity from the
verified ``sub`` claim — never from a request body. HS256 only (the
Supabase project JWT secret); a JWKS/RS256 path is a recorded follow-up
in ADR-051 if the project uses new-style signing keys.
"""

from datetime import UTC, datetime

import jwt as pyjwt
from pydantic import BaseModel, ConfigDict


class AuthError(Exception):
    """Token failed verification — always maps to HTTP 401."""


class TokenClaims(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    tenant_id: str
    phone: str | None
    expires_at: datetime


def verify_token(token: str, *, secret: str, issuer: str) -> TokenClaims:
    try:
        payload = pyjwt.decode(
            token,
            secret,
            algorithms=["HS256"],
            audience="authenticated",
            issuer=issuer,
            options={"require": ["exp", "sub", "aud", "iss"]},
        )
    except pyjwt.PyJWTError as exc:
        raise AuthError(f"token rejected: {type(exc).__name__}") from exc
    return TokenClaims(
        tenant_id=str(payload["sub"]),
        phone=payload.get("phone"),
        expires_at=datetime.fromtimestamp(payload["exp"], tz=UTC),
    )
