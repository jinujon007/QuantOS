"""Strategy CRUD route tests (AT-004). pg-marked: full stack through
real Postgres. Tenant isolation: cross-tenant reads/writes are 404."""

import os
import uuid
from datetime import UTC, datetime, timedelta

import jwt as pyjwt
import pytest
from fastapi.testclient import TestClient

from algotrader.backend.app.config import AppSettings
from algotrader.backend.app.main import create_app

DATABASE_URL = os.environ.get("ALGOTRADER_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.pg,
    pytest.mark.skipif(DATABASE_URL is None, reason="ALGOTRADER_TEST_DATABASE_URL unset"),
]

TEST_SECRET = "test-secret"  # mirrors test_app.py (test tree has no packages)
TEST_SUPABASE_URL = "https://proj.supabase.co"

VALID_DOC: dict[str, object] = {
    "dsl_version": "1.0",
    "name": "RSI dip buyer",
    "universe": {"source": "pit_index", "index": "NIFTY500"},
    "entry": {"all": [{"left": {"indicator": {"type": "RSI", "period": 14}}, "op": "<", "right": {"value": 30}}]},
    "exit": {"any": [{"left": {"indicator": {"type": "RSI", "period": 14}}, "op": ">", "right": {"value": 70}}]},
    "risk": {
        "stop_loss_pct": 0.05,
        "target_pct": None,
        "position_sizing": {"method": "equal_weight", "max_positions": 10},
        "max_deployed_pct": 1.0,
    },
    "schedule": {"frequency": "daily", "days": ["MON", "TUE", "WED", "THU", "FRI"]},
}


def bearer(sub: str) -> dict[str, str]:
    token = pyjwt.encode(
        {
            "sub": sub,
            "aud": "authenticated",
            "iss": f"{TEST_SUPABASE_URL}/auth/v1",
            "exp": datetime.now(UTC) + timedelta(hours=1),
        },
        TEST_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture()
def client():  # type: ignore[no-untyped-def]
    assert DATABASE_URL is not None
    settings = AppSettings(
        environment="dev",
        supabase_url=TEST_SUPABASE_URL,
        supabase_jwt_secret=TEST_SECRET,
        database_url=DATABASE_URL,
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_crud_round_trip(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    created = client.post("/api/strategies", headers=bearer(tenant), json={"doc": VALID_DOC})
    assert created.status_code == 201
    sid = created.json()["id"]
    assert created.json()["name"] == "RSI dip buyer"

    listed = client.get("/api/strategies", headers=bearer(tenant)).json()
    assert [row["id"] for row in listed] == [sid]

    fetched = client.get(f"/api/strategies/{sid}", headers=bearer(tenant)).json()
    assert fetched["doc"]["risk"]["stop_loss_pct"] == 0.05

    doc2 = dict(VALID_DOC, name="Renamed")
    updated = client.put(f"/api/strategies/{sid}", headers=bearer(tenant), json={"doc": doc2})
    assert updated.status_code == 200
    assert updated.json()["name"] == "Renamed"

    assert client.delete(f"/api/strategies/{sid}", headers=bearer(tenant)).status_code == 204
    assert client.get(f"/api/strategies/{sid}", headers=bearer(tenant)).status_code == 404


def test_invalid_doc_is_422_with_location(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    bad = dict(VALID_DOC, risk=dict(VALID_DOC["risk"], stop_loss_pct=0.9))  # type: ignore[call-overload]
    response = client.post("/api/strategies", headers=bearer(tenant), json={"doc": bad})
    assert response.status_code == 422
    assert any("stop_loss_pct" in str(err.get("loc")) for err in response.json()["detail"])


def test_cross_tenant_access_is_404(client: TestClient) -> None:
    tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
    sid = client.post("/api/strategies", headers=bearer(tenant_a), json={"doc": VALID_DOC}).json()["id"]

    assert client.get(f"/api/strategies/{sid}", headers=bearer(tenant_b)).status_code == 404
    assert client.put(f"/api/strategies/{sid}", headers=bearer(tenant_b), json={"doc": VALID_DOC}).status_code == 404
    assert client.delete(f"/api/strategies/{sid}", headers=bearer(tenant_b)).status_code == 404
    # A's strategy untouched throughout.
    assert client.get(f"/api/strategies/{sid}", headers=bearer(tenant_a)).status_code == 200


def test_garbage_id_is_404_not_500(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    assert client.get("/api/strategies/not-a-uuid", headers=bearer(tenant)).status_code == 404


def test_list_is_tenant_filtered(client: TestClient) -> None:
    tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
    client.post("/api/strategies", headers=bearer(tenant_a), json={"doc": VALID_DOC})
    assert client.get("/api/strategies", headers=bearer(tenant_b)).json() == []
