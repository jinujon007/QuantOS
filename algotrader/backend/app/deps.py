"""FastAPI dependencies: verified claims, fail-closed service guards (AT-001).

Tenant identity comes exclusively from the verified JWT (ADR-047) —
request bodies and query params are never consulted for it.
"""

from collections.abc import Iterator
from typing import Annotated, Any

import psycopg
from fastapi import Depends, HTTPException, Request

from algotrader.backend.adapters import db
from algotrader.backend.app.auth import AuthError, TokenClaims, verify_token
from algotrader.backend.app.config import AppSettings


def app_settings(request: Request) -> AppSettings:
    settings: AppSettings = request.app.state.settings
    return settings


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
