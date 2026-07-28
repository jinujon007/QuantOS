"""Settings — fail-closed, immutable, resolved once at process start.

Mirrors the quantos_core config discipline (ADR-013 pattern): pydantic
frozen model, extra='forbid', invalid environment refuses to boot.
"""

import os
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

_ENV_VAR = "ALGOTRADER_ENV"

# Blank is unset, never "configured with an empty value": an empty HS256
# key verifies attacker-forged tokens for any tenant, so the credential
# must be absent (503 fail-closed) rather than present-and-useless.
_Credential = Annotated[str, Field(min_length=1)]


class AppSettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    environment: Literal["dev", "demo"]
    # Auth/DB are optional so the app boots in a bare dev checkout;
    # endpoints that need them fail closed (503) when unset (AT-001).
    supabase_url: _Credential | None = None
    supabase_jwt_secret: _Credential | None = None
    database_url: _Credential | None = None


def _env(name: str) -> str | None:
    return (os.environ.get(name) or "").strip() or None


def load_settings() -> AppSettings:
    """Resolve settings from the environment; unknown values raise."""
    return AppSettings(
        environment=os.environ.get(_ENV_VAR, "dev"),
        supabase_url=_env("ALGOTRADER_SUPABASE_URL"),
        supabase_jwt_secret=_env("ALGOTRADER_SUPABASE_JWT_SECRET"),
        database_url=_env("ALGOTRADER_DATABASE_URL"),
    )
