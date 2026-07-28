"""Backtest queue + routes, end to end through real Postgres (AT-003).

The worker's execute_one runs with an injected synthetic price loader —
no bhavcopy archive needed in tests (fixture-based, Constitution VII).
"""

import json
import os
import uuid
from datetime import UTC, date, datetime, timedelta

import jwt as pyjwt
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from algotrader.backend.adapters import backtests, db
from algotrader.backend.app import routes_backtests
from algotrader.backend.app.config import AppSettings
from algotrader.backend.app.main import create_app
from algotrader.backend.app.routes_backtests import MAX_PENDING_PER_TENANT
from algotrader.backend.domain.dsl import StrategyDoc
from algotrader.backend.workers.runner import execute_one, tradeable_from, universe_tickers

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


def test_coverage_reports_the_priced_window(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    body = client.get("/api/backtests/coverage", headers=bearer(tenant))
    assert body.status_code == 200
    window = body.json()
    assert window["start"] == "2024-07-01"
    assert date.fromisoformat(window["end"]) >= date.fromisoformat(window["start"])


def test_end_date_beyond_the_archive_is_rejected(client: TestClient, tmp_path, monkeypatch: pytest.MonkeyPatch) -> None:  # type: ignore[no-untyped-def]
    # Queuing a job that can only die on a missing session reads to the user
    # as "our engine broke" — reject it at the door instead. The archive is
    # stubbed so the window is fixed regardless of how current the real one is.
    (tmp_path / "BhavCopy_NSE_CM_0_0_0_20250301_F_0000.csv.zip").touch()
    monkeypatch.setattr(routes_backtests, "_ARCHIVE_DIR", tmp_path)

    tenant = str(uuid.uuid4())
    sid = _create_strategy(client, tenant)
    assert client.get("/api/backtests/coverage", headers=bearer(tenant)).json()["end"] == "2025-03-01"

    response = client.post(
        "/api/backtests",
        headers=bearer(tenant),
        json={
            "strategy_id": sid,
            "start_date": "2025-01-01",
            "end_date": "2025-06-01",
            "initial_capital": 100000,
        },
    )
    assert response.status_code == 422
    assert "2025-03-01" in response.json()["detail"]

    # The last archived session itself is accepted.
    ok = client.post(
        "/api/backtests",
        headers=bearer(tenant),
        json={
            "strategy_id": sid,
            "start_date": "2025-01-01",
            "end_date": "2025-03-01",
            "initial_capital": 100000,
        },
    )
    assert ok.status_code == 201


def test_pending_backtests_are_capped_per_tenant(client: TestClient) -> None:
    # One shared worker drains this queue before every tenant's paper
    # cycles, so an unbounded backlog is a cross-tenant availability bug.
    tenant = str(uuid.uuid4())
    sid = _create_strategy(client, tenant)
    for _ in range(MAX_PENDING_PER_TENANT):
        assert (
            client.post("/api/backtests", headers=bearer(tenant), json={"strategy_id": sid, **REQUEST}).status_code
            == 201
        )
    blocked = client.post("/api/backtests", headers=bearer(tenant), json={"strategy_id": sid, **REQUEST})
    assert blocked.status_code == 429

    # A different tenant is unaffected by this one's backlog.
    other = str(uuid.uuid4())
    other_sid = _create_strategy(client, other)
    assert (
        client.post("/api/backtests", headers=bearer(other), json={"strategy_id": other_sid, **REQUEST}).status_code
        == 201
    )


def test_stale_running_jobs_are_requeued(client: TestClient) -> None:
    # claim_next commits 'running' before execution; a worker killed
    # mid-job would otherwise leave the user watching a spinner forever.
    tenant = str(uuid.uuid4())
    sid = _create_strategy(client, tenant)
    bid = client.post("/api/backtests", headers=bearer(tenant), json={"strategy_id": sid, **REQUEST}).json()["id"]

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        claimed = backtests.claim_next(conn)
        assert claimed is not None
        with conn.transaction():  # pretend the worker died an hour ago
            conn.execute("UPDATE backtests SET started_at = now() - interval '2 hours' WHERE status = 'running'")
        assert backtests.requeue_stale(conn) >= 1
        row = backtests.get_backtest(conn, tenant, bid)
    assert row is not None
    assert row.status in ("queued", "running")  # back in the queue, not stranded


def test_fresh_running_jobs_are_left_alone(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    sid = _create_strategy(client, tenant)
    client.post("/api/backtests", headers=bearer(tenant), json={"strategy_id": sid, **REQUEST})

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        claimed = backtests.claim_next(conn)
        assert claimed is not None
        requeued = backtests.requeue_stale(conn)
        row = backtests.load_claimed(conn, claimed[0])
    assert requeued == 0  # a job that started seconds ago is still working
    assert row is not None and row.status == "running"


def test_universe_tickers_are_normalized_to_bhavcopy_symbols() -> None:
    # The PIT store keeps yfinance-form tickers; bhavcopy publishes bare
    # symbols. Without normalization every symbol misses and the quality
    # gate rejects the frame ("no close for sessions ...") — which is how
    # this shipped: the production path had never run end to end.
    class Store:
        def get_universe(self, as_of):  # type: ignore[no-untyped-def]
            # DUMMY* are NSE placeholders created during a restructuring
            # (DUMMYVEDL1..4, Vedanta demerger). They never trade, so one
            # left in the list fails the whole frame's quality gate.
            return ["RELIANCE.NS", "360ONE.NS", "TCS", "DUMMYVEDL1.NS"]

    doc = StrategyDoc.model_validate(DOC)
    assert universe_tickers(Store(), doc, date(2026, 7, 24)) == ["RELIANCE", "360ONE", "TCS"]


def test_universe_tickers_fail_closed_off_nifty500() -> None:
    class Store:
        def get_universe(self, as_of):  # type: ignore[no-untyped-def]
            return ["RELIANCE.NS"]

    doc = StrategyDoc.model_validate({**DOC, "universe": {"source": "pit_index", "index": "NIFTY50"}})
    with pytest.raises(ValueError, match="NIFTY500"):
        universe_tickers(Store(), doc, date(2026, 7, 24))


def test_tradeable_from_drops_members_not_yet_listed(tmp_path) -> None:  # type: ignore[no-untyped-def]
    # A backtest applies today's index membership to a past window, so it
    # always names companies that listed part-way through it (ABDL has no
    # close on 2024-07-01). The frame's quality gate rejects any hole, so
    # one recent listing would fail the whole backtest.
    from unittest.mock import patch

    with patch("algotrader.backend.workers.runner.symbols_trading_on", return_value=frozenset({"RELIANCE", "TCS"})):
        with patch("algotrader.backend.workers.runner.symbols_with_unpriceable_actions", return_value=frozenset()):
            names = tradeable_from(tmp_path, tmp_path, ["RELIANCE", "ABDL", "TCS"], [date(2024, 7, 1)])
        assert names == ["RELIANCE", "TCS"]


def test_tradeable_from_keeps_everything_when_the_session_is_missing(tmp_path) -> None:  # type: ignore[no-untyped-def]
    # No archived file for that session: say nothing and let the price
    # loader raise its own, more specific error.
    names = ["RELIANCE", "ABDL"]
    assert tradeable_from(tmp_path, tmp_path, names, [date(2024, 7, 1)]) == names


def test_tradeable_from_drops_names_with_unpriceable_actions(tmp_path) -> None:  # type: ignore[no-untyped-def]
    # A demerger or buy-back moves the price by an amount NSE's record does
    # not state, so the engine refuses to adjust and its quality gate halts
    # on the jump. One such name in a 500-name window would fail the whole
    # backtest, so the name leaves the universe instead.
    from unittest.mock import patch

    with (
        patch(
            "algotrader.backend.workers.runner.symbols_trading_on",
            return_value=frozenset({"RELIANCE", "ITC", "TCS"}),
        ),
        patch(
            "algotrader.backend.workers.runner.symbols_with_unpriceable_actions",
            return_value=frozenset({"ITC"}),
        ),
    ):
        names = tradeable_from(tmp_path, tmp_path, ["RELIANCE", "ITC", "TCS"], [date(2024, 7, 1)])
    assert names == ["RELIANCE", "TCS"]


def test_stale_running_job_is_requeued_and_fresh_one_is_not(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    sid = _create_strategy(client, tenant)
    client.post("/api/backtests", headers=bearer(tenant), json={"strategy_id": sid, **REQUEST})

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        claimed = backtests.claim_next(conn)
        assert claimed is not None
        assert backtests.requeue_stale(conn) == 0  # started seconds ago: still working
        with conn.transaction():  # pretend the worker died two hours ago
            conn.execute("UPDATE backtests SET started_at = now() - interval '2 hours' WHERE status = 'running'")
        assert backtests.requeue_stale(conn) >= 1
        row = backtests.load_claimed(conn, claimed[0])
    assert row is not None and row.status == "queued"  # claimable again, not stranded
