"""FastAPI dependencies: verified claims, fail-closed service guards (AT-001).

Tenant identity comes exclusively from the verified JWT (ADR-047) —
request bodies and query params are never consulted for it.
"""

import uuid
from collections.abc import Iterator
from functools import lru_cache
from typing import Annotated, Any

import jwt as pyjwt
import psycopg
from fastapi import Depends, HTTPException, Request

from algotrader.backend.adapters import db
from algotrader.backend.app.auth import AuthError, TokenClaims, verify_token
from algotrader.backend.app.config import AppSettings

MIN_CAPITAL = 10_000.0
MAX_CAPITAL = 10_000_000.0


def uuid_or_404(value: str) -> str:
    """Normalize a path id, or 404. A malformed id is indistinguishable
    from someone else's id by design — no existence oracle (ADR-047)."""
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="not found") from None


def app_settings(request: Request) -> AppSettings:
    settings: AppSettings = request.app.state.settings
    return settings


@lru_cache(maxsize=4)
def _jwks_client(supabase_url: str) -> pyjwt.PyJWKClient:
    # PyJWKClient caches fetched keys; one client per project URL.
    return pyjwt.PyJWKClient(f"{supabase_url}/auth/v1/.well-known/jwks.json")


def current_claims(
    request: Request,
    settings: Annotated[AppSettings, Depends(app_settings)],
) -> TokenClaims:
    if settings.supabase_url is None or settings.supabase_jwt_secret is None:
        # Auth not configured: refuse service rather than guess (fail-closed).
        raise HTTPException(status_code=503, detail="authentication not configured")
    header = request.headers.get("Authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=401, detail="missing bearer token")
    try:
        return verify_token(
            token,
            secret=settings.supabase_jwt_secret,
            issuer=f"{settings.supabase_url}/auth/v1",
            jwks_client=_jwks_client(settings.supabase_url),
        )
    except AuthError as exc:
        raise HTTPException(status_code=401, detail="invalid token") from exc


Claims = Annotated[TokenClaims, Depends(current_claims)]


def _get_db(request: Request) -> Iterator[psycopg.Connection[Any]]:
    settings: AppSettings = request.app.state.settings
    if settings.database_url is None:
        raise HTTPException(status_code=503, detail="database not configured")
    # ponytail: one connection per request; psycopg_pool when latency matters.
    with db.connect(settings.database_url) as conn:
        yield conn


Db = Annotated[psycopg.Connection[Any], Depends(_get_db)]
