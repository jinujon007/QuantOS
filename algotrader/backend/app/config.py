"""Settings — fail-closed, immutable, resolved once at process start.

Mirrors the quantos_core config discipline (ADR-013 pattern): pydantic
frozen model, extra='forbid', invalid environment refuses to boot.
"""

import os
from typing import Literal

from pydantic import BaseModel, ConfigDict

_ENV_VAR = "ALGOTRADER_ENV"


class AppSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    environment: Literal["dev", "demo"]
    # Auth/DB are optional so the app boots in a bare dev checkout;
    # endpoints that need them fail closed (503) when unset (AT-001).
    supabase_url: str | None = None
    supabase_jwt_secret: str | None = None
    database_url: str | None = None


def load_settings() -> AppSettings:
    """Resolve settings from the environment; unknown values raise."""
    return AppSettings(
        environment=os.environ.get(_ENV_VAR, "dev"),
        supabase_url=os.environ.get("ALGOTRADER_SUPABASE_URL"),
        supabase_jwt_secret=os.environ.get("ALGOTRADER_SUPABASE_JWT_SECRET"),
        database_url=os.environ.get("ALGOTRADER_DATABASE_URL"),
    )
