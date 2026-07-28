"""App factory. Run: uvicorn "algotrader.backend.app.main:create_app" --factory"""

from fastapi import FastAPI

from algotrader.backend.app.config import AppSettings, load_settings


def create_app(settings: AppSettings | None = None) -> FastAPI:
    resolved = settings if settings is not None else load_settings()
    app = FastAPI(title="AlgoTrader", docs_url=None, redoc_url=None)

    @app.get("/api/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "env": resolved.environment}

    return app
