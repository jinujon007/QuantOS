"""Postgres adapter tests (AT-001). Marked `pg`: they need a real
Postgres — locally the compose db, in CI a service container. Skipped
when ALGOTRADER_TEST_DATABASE_URL is unset (fixture-based offline
default, Constitution Part VII: no live network in the default run)."""

import os
import uuid

import pytest

from algotrader.backend.adapters import db

DATABASE_URL = os.environ.get("ALGOTRADER_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.pg,
    pytest.mark.skipif(DATABASE_URL is None, reason="ALGOTRADER_TEST_DATABASE_URL unset"),
]


@pytest.fixture()
def conn():  # type: ignore[no-untyped-def]
    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as connection:
        db.run_migrations(connection)
        yield connection


def test_migrations_idempotent() -> None:
    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as connection:
        first = db.run_migrations(connection)
        second = db.run_migrations(connection)
    assert second == []
    assert isinstance(first, list)


def test_profile_create_then_get_stable(conn) -> None:  # type: ignore[no-untyped-def]
    tenant = str(uuid.uuid4())
    created = db.get_or_create_profile(conn, tenant, "+911234567890")
    again = db.get_or_create_profile(conn, tenant, None)
    assert created.user_id == tenant
    assert again.phone == "+911234567890"  # None never clobbers a known phone
    assert again.created_at == created.created_at


def test_update_display_name(conn) -> None:  # type: ignore[no-untyped-def]
    tenant = str(uuid.uuid4())
    db.get_or_create_profile(conn, tenant, None)
    updated = db.update_display_name(conn, tenant, "Trader One")
    assert updated is not None and updated.display_name == "Trader One"


def test_update_missing_profile_returns_none(conn) -> None:  # type: ignore[no-untyped-def]
    assert db.update_display_name(conn, str(uuid.uuid4()), "ghost") is None


def test_route_tenant_scoping_from_token_not_body() -> None:
    """PATCH as tenant A must never leak into tenant B's profile (ADR-047)."""
    from datetime import UTC, datetime, timedelta

    import jwt as pyjwt
    from fastapi.testclient import TestClient

    from algotrader.backend.app.config import AppSettings
    from algotrader.backend.app.main import create_app

    TEST_SECRET = "test-secret"  # mirrors test_app.py (test tree has no packages)
    TEST_SUPABASE_URL = "https://proj.supabase.co"

    def bearer(sub: str) -> dict[str, str]:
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

    assert DATABASE_URL is not None
    settings = AppSettings(
        environment="dev",
        supabase_url=TEST_SUPABASE_URL,
        supabase_jwt_secret=TEST_SECRET,
        database_url=DATABASE_URL,
    )
    tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
    with TestClient(create_app(settings)) as client:
        response = client.patch("/api/me", headers=bearer(tenant_a), json={"display_name": "Tenant A"})
        assert response.status_code == 200
        assert response.json()["display_name"] == "Tenant A"

        b_view = client.get("/api/me", headers=bearer(tenant_b)).json()
        assert b_view["tenant_id"] == tenant_b
        assert b_view["display_name"] is None  # A's write invisible to B


def test_audit_appends(conn) -> None:  # type: ignore[no-untyped-def]
    tenant = str(uuid.uuid4())
    db.append_audit(conn, tenant, "test.event", {"k": "v"})
    row = conn.execute("SELECT action, detail FROM audit_log WHERE user_id = %s", (tenant,)).fetchone()
    assert row is not None
    assert row[0] == "test.event"
    assert row[1] == {"k": "v"}
