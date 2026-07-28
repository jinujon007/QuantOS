"""AT-000/AT-001 app slice: health, fail-closed settings, auth dependency."""

from datetime import UTC, datetime, timedelta

import jwt as pyjwt
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from algotrader.backend.app.config import AppSettings, load_settings
from algotrader.backend.app.main import create_app

TEST_SECRET = "test-secret"
TEST_SUPABASE_URL = "https://proj.supabase.co"


def auth_settings() -> AppSettings:
    return AppSettings(
        environment="dev",
        supabase_url=TEST_SUPABASE_URL,
        supabase_jwt_secret=TEST_SECRET,
    )


def bearer(sub: str = "11111111-1111-1111-1111-111111111111") -> dict[str, str]:
    token = pyjwt.encode(
        {
            "sub": sub,
            "aud": "authenticated",
            "iss": f"{TEST_SUPABASE_URL}/auth/v1",
            "exp": datetime.now(UTC) + timedelta(hours=1),
            "phone": "+919999999999",
        },
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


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


def test_me_without_header_is_401() -> None:
    client = TestClient(create_app(auth_settings()))
    assert client.get("/api/me").status_code == 401


def test_me_with_garbage_token_is_401() -> None:
    client = TestClient(create_app(auth_settings()))
    response = client.get("/api/me", headers={"Authorization": "Bearer junk"})
    assert response.status_code == 401


def test_me_when_auth_unconfigured_is_503() -> None:
    # No supabase settings at all: auth cannot be verified — fail closed.
    client = TestClient(create_app(AppSettings(environment="dev")))
    assert client.get("/api/me", headers=bearer()).status_code == 503


def test_me_valid_token_without_db_is_503() -> None:
    # Auth ok but no database configured: profile storage unavailable.
    client = TestClient(create_app(auth_settings()))
    assert client.get("/api/me", headers=bearer()).status_code == 503


def test_health_stays_public() -> None:
    client = TestClient(create_app(auth_settings()))
    assert client.get("/api/health").status_code == 200


def test_settings_auth_fields_default_none() -> None:
    settings = AppSettings(environment="dev")
    assert settings.supabase_url is None
    assert settings.supabase_jwt_secret is None
    assert settings.database_url is None


def test_blank_auth_env_is_treated_as_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    # A declared-but-empty env var ("VAR=" in a .env, an unset compose
    # interpolation) must not be mistaken for a configured secret — an
    # empty HS256 key verifies attacker-forged tokens for any tenant.
    monkeypatch.setenv("ALGOTRADER_ENV", "dev")
    monkeypatch.setenv("ALGOTRADER_SUPABASE_URL", "")
    monkeypatch.setenv("ALGOTRADER_SUPABASE_JWT_SECRET", "")
    monkeypatch.setenv("ALGOTRADER_DATABASE_URL", "   ")
    settings = load_settings()
    assert settings.supabase_url is None
    assert settings.supabase_jwt_secret is None
    assert settings.database_url is None
    client = TestClient(create_app(settings))
    assert client.get("/api/me", headers=bearer()).status_code == 503


def test_blank_secret_cannot_be_injected_into_settings() -> None:
    # Defense in depth: even constructed directly, a blank credential refuses.
    with pytest.raises(ValidationError):
        AppSettings(environment="dev", supabase_jwt_secret="")


def test_load_settings_reads_auth_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("ALGOTRADER_ENV", "dev")
    monkeypatch.setenv("ALGOTRADER_SUPABASE_URL", "https://proj.supabase.co")
    monkeypatch.setenv("ALGOTRADER_SUPABASE_JWT_SECRET", "s3cret")
    monkeypatch.setenv("ALGOTRADER_DATABASE_URL", "postgresql://u:p@localhost/algotrader")
    settings = load_settings()
    assert settings.supabase_url == "https://proj.supabase.co"
    assert settings.supabase_jwt_secret == "s3cret"
    assert settings.database_url == "postgresql://u:p@localhost/algotrader"
