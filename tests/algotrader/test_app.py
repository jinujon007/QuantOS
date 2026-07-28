"""AT-000 app-factory slice: health endpoint + fail-closed settings."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from algotrader.backend.app.config import AppSettings, load_settings
from algotrader.backend.app.main import create_app


def test_health_endpoint() -> None:
    client = TestClient(create_app(AppSettings(environment="dev")))
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "env": "dev"}


def test_settings_reject_unknown_environment() -> None:
    with pytest.raises(ValidationError):
        AppSettings(environment="prod")  # type: ignore[arg-type]


def test_settings_reject_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        AppSettings(environment="dev", debug=True)  # type: ignore[call-arg]


def test_load_settings_reads_env_and_defaults_dev(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("ALGOTRADER_ENV", raising=False)
    assert load_settings().environment == "dev"
    monkeypatch.setenv("ALGOTRADER_ENV", "demo")
    assert load_settings().environment == "demo"


def test_load_settings_fails_closed_on_garbage(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALGOTRADER_ENV", "production-ish")
    with pytest.raises(ValidationError):
        load_settings()
