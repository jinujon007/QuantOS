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


def load_settings() -> AppSettings:
    """Resolve settings from the environment; unknown values raise."""
    return AppSettings(environment=os.environ.get(_ENV_VAR, "dev"))
