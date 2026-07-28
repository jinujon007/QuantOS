"""Stateless Supabase JWT verification (AT-001, ADR-047; ES256 added
when the first real Supabase project shipped asymmetric signing keys —
the ADR-051 JWKS trigger).

The backend never calls Supabase's auth API: HS256 tokens verify against
the project's legacy JWT secret, ES256 tokens against the project's
published JWKS (fetched and cached by PyJWKClient). Any other algorithm,
issuer, audience, or expiry problem fails closed. Tenant identity comes
from the verified ``sub`` claim — never from a request body.
"""

from datetime import UTC, datetime
from typing import Protocol

import jwt as pyjwt
from pydantic import BaseModel, ConfigDict


class AuthError(Exception):
    """Token failed verification — always maps to HTTP 401."""


class SigningKeyResolver(Protocol):
    """The slice of jwt.PyJWKClient the verifier needs (test-injectable)."""

    def get_signing_key_from_jwt(self, token: str) -> pyjwt.PyJWK: ...


class TokenClaims(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    tenant_id: str
    phone: str | None
    expires_at: datetime


def verify_token(
    token: str,
    *,
    secret: str,
    issuer: str,
    jwks_client: SigningKeyResolver | None = None,
) -> TokenClaims:
    try:
        header = pyjwt.get_unverified_header(token)
    except pyjwt.PyJWTError as exc:
        raise AuthError(f"token rejected: {type(exc).__name__}") from exc

    algorithm = header.get("alg")
    key: str | pyjwt.PyJWK
    if algorithm == "HS256":
        key = secret
    elif algorithm in ("ES256", "RS256") and jwks_client is not None:
        try:
            key = jwks_client.get_signing_key_from_jwt(token)
        except pyjwt.PyJWTError as exc:
            raise AuthError(f"signing key unavailable: {type(exc).__name__}") from exc
    else:
        raise AuthError(f"token rejected: unsupported algorithm {algorithm!r}")

    try:
        payload = pyjwt.decode(
            token,
            key,
            algorithms=[algorithm],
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
