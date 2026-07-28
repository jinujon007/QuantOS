"""App factory. Run: uvicorn "algotrader.backend.app.main:create_app" --factory"""

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from pydantic import BaseModel, Field

from algotrader.backend.adapters import db
from algotrader.backend.app.config import AppSettings, load_settings
from algotrader.backend.app.deps import Claims, Db
from algotrader.backend.app.routes_backtests import router as backtests_router
from algotrader.backend.app.routes_dashboard import router as dashboard_router
from algotrader.backend.app.routes_deployments import router as deployments_router
from algotrader.backend.app.routes_strategies import router as strategies_router


class NamePatch(BaseModel):
    display_name: str = Field(min_length=1, max_length=60)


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

    app.include_router(strategies_router)
    app.include_router(backtests_router)
    app.include_router(deployments_router)
    app.include_router(dashboard_router)
    return app
