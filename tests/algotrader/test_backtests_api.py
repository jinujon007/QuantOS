"""Backtest queue + routes, end to end through real Postgres (AT-003).

The worker's execute_one runs with an injected synthetic price loader —
no bhavcopy archive needed in tests (fixture-based, Constitution VII).
"""

import json
import os
import uuid
from datetime import UTC, datetime, timedelta

import jwt as pyjwt
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from algotrader.backend.adapters import db
from algotrader.backend.app.config import AppSettings
from algotrader.backend.app.main import create_app
from algotrader.backend.workers.runner import execute_one

DATABASE_URL = os.environ.get("ALGOTRADER_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.pg,
    pytest.mark.skipif(DATABASE_URL is None, reason="ALGOTRADER_TEST_DATABASE_URL unset"),
]

TEST_SECRET = "test-secret"  # mirrors test_app.py (test tree has no packages)
TEST_SUPABASE_URL = "https://proj.supabase.co"

DOC: dict[str, object] = {
    "dsl_version": "1.0",
    "name": "close above sma",
    "universe": {"source": "pit_index", "index": "NIFTY500"},
    "entry": {"all": [{"left": {"price": True}, "op": ">", "right": {"indicator": {"type": "SMA", "period": 3}}}]},
    "exit": {"any": [{"left": {"price": True}, "op": "<", "right": {"indicator": {"type": "SMA", "period": 3}}}]},
    "risk": {
        "stop_loss_pct": 0.1,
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


@pytest.fixture(autouse=True)
def drained_queue():  # type: ignore[no-untyped-def]
    # The dev DB persists across runs; stale queued rows from earlier
    # tests/runs would be claimed before this test's own job. Drain first.
    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        db.run_migrations(conn)
        while execute_one(conn, synthetic_loader):
            pass
    yield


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


def synthetic_loader(doc, start, end):  # type: ignore[no-untyped-def]
    index = pd.bdate_range(start, end)
    base = [10.0] * 3 + [13.0 + 0.1 * i for i in range(len(index) - 3)]
    return pd.DataFrame({"AAA": base[: len(index)]}, index=index)


def _create_strategy(client: TestClient, tenant: str) -> str:
    response = client.post("/api/strategies", headers=bearer(tenant), json={"doc": DOC})
    assert response.status_code == 201
    return str(response.json()["id"])


REQUEST = {"start_date": "2025-01-01", "end_date": "2025-03-01", "initial_capital": 100000}


def test_full_cycle_request_run_fetch(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    sid = _create_strategy(client, tenant)
    created = client.post("/api/backtests", headers=bearer(tenant), json={"strategy_id": sid, **REQUEST})
    assert created.status_code == 201
    assert created.json()["status"] == "queued"
    bid = created.json()["id"]

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        assert execute_one(conn, synthetic_loader) is True
        assert execute_one(conn, synthetic_loader) is False  # queue drained

    detail = client.get(f"/api/backtests/{bid}", headers=bearer(tenant)).json()
    assert detail["status"] == "done"
    assert detail["metrics"]["num_trades"] >= 1
    assert len(detail["equity"]) > 0
    assert detail["doc"]["name"] == "close above sma"


def test_snapshot_immune_to_strategy_edit(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    sid = _create_strategy(client, tenant)
    bid = client.post("/api/backtests", headers=bearer(tenant), json={"strategy_id": sid, **REQUEST}).json()["id"]
    renamed = dict(DOC, name="Edited later")
    client.put(f"/api/strategies/{sid}", headers=bearer(tenant), json={"doc": renamed})
    detail = client.get(f"/api/backtests/{bid}", headers=bearer(tenant)).json()
    assert detail["doc"]["name"] == "close above sma"  # snapshot, not a reference


def test_validation_failures(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    sid = _create_strategy(client, tenant)
    h = bearer(tenant)
    too_early = client.post(
        "/api/backtests",
        headers=h,
        json={"strategy_id": sid, "start_date": "2023-01-01", "end_date": "2025-01-01", "initial_capital": 100000},
    )
    assert too_early.status_code == 422 and "2024-07-01" in too_early.json()["detail"]
    backwards = client.post(
        "/api/backtests",
        headers=h,
        json={"strategy_id": sid, "start_date": "2025-03-01", "end_date": "2025-01-01", "initial_capital": 100000},
    )
    assert backwards.status_code == 422
    tiny = client.post(
        "/api/backtests",
        headers=h,
        json={"strategy_id": sid, "start_date": "2025-01-01", "end_date": "2025-03-01", "initial_capital": 100},
    )
    assert tiny.status_code == 422


def test_cross_tenant_isolation(client: TestClient) -> None:
    tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
    sid = _create_strategy(client, tenant_a)
    bid = client.post("/api/backtests", headers=bearer(tenant_a), json={"strategy_id": sid, **REQUEST}).json()["id"]
    assert client.get(f"/api/backtests/{bid}", headers=bearer(tenant_b)).status_code == 404
    assert (
        client.post("/api/backtests", headers=bearer(tenant_b), json={"strategy_id": sid, **REQUEST}).status_code == 404
    )


def test_failed_job_records_error(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    sid = _create_strategy(client, tenant)
    bid = client.post("/api/backtests", headers=bearer(tenant), json={"strategy_id": sid, **REQUEST}).json()["id"]

    def exploding_loader(doc, start, end):  # type: ignore[no-untyped-def]
        raise RuntimeError("archive corrupted")

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        execute_one(conn, exploding_loader)

    detail = client.get(f"/api/backtests/{bid}", headers=bearer(tenant)).json()
    assert detail["status"] == "failed"
    # The reason is tenant-readable: exception class only. The message and
    # traceback (server paths, SQL, operator instructions) stay in the log.
    assert detail["error"] == "RuntimeError"
    assert "archive corrupted" not in json.dumps(detail)
    assert "Traceback" not in json.dumps(detail)
