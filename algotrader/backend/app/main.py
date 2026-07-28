"""App factory. Run: uvicorn "algotrader.backend.app.main:create_app" --factory"""

from collections.abc import Iterator
from contextlib import asynccontextmanager
from typing import Annotated, Any, AsyncIterator

import psycopg
from fastapi import Depends, FastAPI, HTTPException, Request
from pydantic import BaseModel, Field

from algotrader.backend.adapters import db
from algotrader.backend.app.config import AppSettings, load_settings
from algotrader.backend.app.deps import Claims


class NamePatch(BaseModel):
    display_name: str = Field(min_length=1, max_length=60)


def _get_db(request: Request) -> Iterator[psycopg.Connection[Any]]:
    settings: AppSettings = request.app.state.settings
    if settings.database_url is None:
        raise HTTPException(status_code=503, detail="database not configured")
    # ponytail: one connection per request; psycopg_pool when latency matters.
    with db.connect(settings.database_url) as conn:
        yield conn


Db = Annotated[psycopg.Connection[Any], Depends(_get_db)]


def create_app(settings: AppSettings | None = None) -> FastAPI:
    resolved = settings if settings is not None else load_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if resolved.database_url is not None:
            with db.connect(resolved.database_url) as conn:
                db.run_migrations(conn)
        yield

    app = FastAPI(title="AlgoTrader", docs_url=None, redoc_url=None, lifespan=lifespan)
    app.state.settings = resolved

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "env": resolved.environment}

    @app.get("/api/me")
    def me(claims: Claims, conn: Db) -> dict[str, str | None]:
        profile = db.get_profile(conn, claims.tenant_id)
        if profile is None:
            profile = db.get_or_create_profile(conn, claims.tenant_id, claims.phone)
            db.append_audit(conn, claims.tenant_id, "auth.profile_created", {})
        return {
            "tenant_id": profile.user_id,
            "phone": profile.phone,
            "display_name": profile.display_name,
        }

    @app.patch("/api/me")
    def patch_me(body: NamePatch, claims: Claims, conn: Db) -> dict[str, str | None]:
        db.get_or_create_profile(conn, claims.tenant_id, claims.phone)
        profile = db.update_display_name(conn, claims.tenant_id, body.display_name)
        assert profile is not None  # row ensured on the line above
        db.append_audit(conn, claims.tenant_id, "profile.name_changed", {"display_name": body.display_name})
        return {
            "tenant_id": profile.user_id,
            "phone": profile.phone,
            "display_name": profile.display_name,
        }

    return app
