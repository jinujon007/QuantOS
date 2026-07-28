"""Multi-tenant paper trading, end to end through real Postgres (AT-006).

Pins the ADR-048 mechanics: atomic provisioning (state + kill-switch
row), per-tenant isolation (one book's cycle never touches another's),
kill-switch halt, daily-cadence DSL actually cycling daily, stop flow.
"""

import json
import os
import uuid
from datetime import UTC, date, datetime, timedelta

import jwt as pyjwt
import pandas as pd
import pytest
from fastapi.testclient import TestClient

from algotrader.backend.adapters import db, paper
from algotrader.backend.adapters.archive import latest_archived_session
from algotrader.backend.app.config import AppSettings
from algotrader.backend.app.main import create_app
from algotrader.backend.workers.paper_cycle import MAX_ATTEMPTS_PER_SESSION, run_due_cycles
from quantos_core.risk.kill_switch import KillSwitchState

DATABASE_URL = os.environ.get("ALGOTRADER_TEST_DATABASE_URL")

pytestmark = [
    pytest.mark.pg,
    pytest.mark.skipif(DATABASE_URL is None, reason="ALGOTRADER_TEST_DATABASE_URL unset"),
]

TEST_SECRET = "test-secret"  # mirrors test_app.py (test tree has no packages)
TEST_SUPABASE_URL = "https://proj.supabase.co"

DOC: dict[str, object] = {
    "dsl_version": "1.0",
    "name": "always in",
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


def rising_frame(doc, session, held=frozenset()):  # type: ignore[no-untyped-def]
    # 6 business days ending at `session`; entry true on the last days.
    # Held tickers the universe no longer carries still get a price column,
    # mirroring the production loader (a delisted holding must stay sellable).
    index = pd.bdate_range(end=session, periods=6)
    columns = {"AAA": [10.0, 10.0, 10.0, 13.0, 13.5, 14.0]}
    for ticker in sorted(held):
        columns.setdefault(ticker, [9.0, 9.0, 9.0, 9.0, 9.0, 9.0])
    return pd.DataFrame(columns, index=index)


def _deploy(client: TestClient, tenant: str) -> str:
    sid = client.post("/api/strategies", headers=bearer(tenant), json={"doc": DOC}).json()["id"]
    response = client.post("/api/deployments", headers=bearer(tenant), json={"strategy_id": sid, "capital": 100000})
    assert response.status_code == 201
    return str(response.json()["id"])


SESSION = date(2026, 7, 24)  # a Friday


def test_deploy_cycle_and_state_isolation(client: TestClient) -> None:
    tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
    dep_a = _deploy(client, tenant_a)
    dep_b = _deploy(client, tenant_b)

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        ran = run_due_cycles(conn, SESSION, rising_frame)
    assert ran >= 2

    detail_a = client.get(f"/api/deployments/{dep_a}", headers=bearer(tenant_a)).json()
    assert detail_a["last_cycled"] == SESSION.isoformat()
    assert detail_a["pending_orders"], "entry signal should queue a BUY"
    assert detail_a["events"]

    # B sees only its own book; A's deployment 404s for B.
    assert client.get(f"/api/deployments/{dep_a}", headers=bearer(tenant_b)).status_code == 404
    ids_b = [d["id"] for d in client.get("/api/deployments", headers=bearer(tenant_b)).json()]
    assert dep_a not in ids_b and dep_b in ids_b


def test_second_cycle_same_session_is_idempotent(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    dep = _deploy(client, tenant)
    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        run_due_cycles(conn, SESSION, rising_frame)
        before = paper.load_state(conn, dep)
        ran_again = run_due_cycles(conn, SESSION, rising_frame)  # nothing due now
        after = paper.load_state(conn, dep)
    assert before == after
    assert isinstance(ran_again, int)


def test_kill_switch_halts_one_tenant_only(client: TestClient) -> None:
    tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
    dep_a = _deploy(client, tenant_a)
    dep_b = _deploy(client, tenant_b)

    stop = client.post(f"/api/deployments/{dep_a}/stop", headers=bearer(tenant_a))
    assert stop.status_code == 200
    assert stop.json()["status"] == "stopped"

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        run_due_cycles(conn, SESSION, rising_frame)
        state_a = paper.load_state(conn, dep_a)
        state_b = paper.load_state(conn, dep_b)
    assert state_a.last_updated == ""  # stopped book never cycled
    assert state_b.last_updated == SESSION.isoformat()  # neighbor unaffected

    # Stopping twice is a clear conflict, not a silent success.
    assert client.post(f"/api/deployments/{dep_a}/stop", headers=bearer(tenant_a)).status_code == 409


def test_one_tenants_failure_never_blocks_the_fanout(client: TestClient) -> None:
    tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
    dep_a = _deploy(client, tenant_a)
    dep_b = _deploy(client, tenant_b)

    calls: list[str] = []

    def flaky_loader(doc, session, held=frozenset()):  # type: ignore[no-untyped-def]
        calls.append("call")
        if len(calls) == 1:  # first deployment's frame load explodes
            raise RuntimeError("archive hole")
        return rising_frame(doc, session, held)

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        run_due_cycles(conn, SESSION, flaky_loader)

    detail_a = client.get(f"/api/deployments/{dep_a}", headers=bearer(tenant_a)).json()
    detail_b = client.get(f"/api/deployments/{dep_b}", headers=bearer(tenant_b)).json()
    error_events = [e for e in detail_a["events"] if e["kind"] == "error"]
    assert error_events, "failed tenant gets an error event on its own book"
    # The event is tenant-readable: class name only, never the exception text.
    assert error_events[0]["detail"] == {"error_type": "RuntimeError"}
    assert "archive hole" not in json.dumps(detail_a)
    assert detail_b["last_cycled"] == SESSION.isoformat()  # neighbor cycled fine


def test_cross_tenant_deploy_denied(client: TestClient) -> None:
    tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
    sid = client.post("/api/strategies", headers=bearer(tenant_a), json={"doc": DOC}).json()["id"]
    response = client.post("/api/deployments", headers=bearer(tenant_b), json={"strategy_id": sid, "capital": 100000})
    assert response.status_code == 404


def test_latest_archived_session_parses_names(tmp_path) -> None:  # type: ignore[no-untyped-def]
    (tmp_path / "BhavCopy_NSE_CM_0_0_0_20260721_F_0000.csv.zip").touch()
    (tmp_path / "BhavCopy_NSE_CM_0_0_0_20260720_F_0000.csv.zip").touch()
    (tmp_path / "unrelated.txt").touch()
    assert latest_archived_session(tmp_path) == date(2026, 7, 21)
    assert latest_archived_session(tmp_path / "missing") is None


def test_platform_kill_switch_halts_every_tenant(client: TestClient) -> None:
    # The operator's global brake. Nothing else in the suite engages it, so
    # an inverted check or a renamed scope would ship unnoticed.
    tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
    dep_a = _deploy(client, tenant_a)
    dep_b = _deploy(client, tenant_b)

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        platform = paper.KillSwitchRepository(conn, "platform")
        platform.save(KillSwitchState(id="global", engaged=True, reason="operator halt"))
        try:
            ran = run_due_cycles(conn, SESSION, rising_frame)
            state_a = paper.load_state(conn, dep_a)
            state_b = paper.load_state(conn, dep_b)
        finally:  # never leave the shared dev database halted
            platform.save(KillSwitchState(id="global", engaged=False, reason="test cleanup"))

    assert ran == 0
    assert state_a.last_updated == "" and state_b.last_updated == ""


def test_engaged_tenant_switch_halts_an_active_book(client: TestClient) -> None:
    # Distinct from the stop flow: here the deployment stays 'active' and
    # only the switch is engaged, which is the operator's per-book brake.
    tenant = str(uuid.uuid4())
    dep = _deploy(client, tenant)

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        switch = paper.KillSwitchRepository(conn, f"deployment:{dep}")
        switch.save(KillSwitchState(id="global", engaged=True, reason="operator halt"))
        run_due_cycles(conn, SESSION, rising_frame)
        state = paper.load_state(conn, dep)

    assert state.last_updated == ""  # book untouched
    detail = client.get(f"/api/deployments/{dep}", headers=bearer(tenant)).json()
    assert detail["last_cycled"] == SESSION.isoformat()  # marked, not retried
    assert any(e["kind"] == "halt" for e in detail["events"])


def test_stop_engages_the_kill_switch_row(client: TestClient) -> None:
    # ADR-048 says stop is atomic: status AND switch. Every other assertion
    # in this file is satisfied by the status flip alone.
    tenant = str(uuid.uuid4())
    dep = _deploy(client, tenant)
    assert client.post(f"/api/deployments/{dep}/stop", headers=bearer(tenant)).status_code == 200

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        switch = paper.KillSwitchRepository(conn, f"deployment:{dep}").get("global")
    assert switch.engaged is True
    assert switch.reason == "stopped by user"


def test_cross_tenant_stop_is_404_and_leaves_the_book_running(client: TestClient) -> None:
    # The mutating cross-tenant path: a dropped user_id in stop's WHERE
    # clause would let anyone halt a stranger's live book.
    tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
    dep_a = _deploy(client, tenant_a)

    assert client.post(f"/api/deployments/{dep_a}/stop", headers=bearer(tenant_b)).status_code == 404

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        ran = run_due_cycles(conn, SESSION, rising_frame)
        state = paper.load_state(conn, dep_a)
    assert ran >= 1
    assert state.last_updated == SESSION.isoformat()  # still cycling


def test_garbage_deployment_id_is_404_not_500(client: TestClient) -> None:
    tenant = str(uuid.uuid4())
    assert client.get("/api/deployments/not-a-uuid", headers=bearer(tenant)).status_code == 404
    assert client.post("/api/deployments/not-a-uuid/stop", headers=bearer(tenant)).status_code == 404


def test_dashboard_aggregates_and_scopes(client: TestClient) -> None:
    tenant_a, tenant_b = str(uuid.uuid4()), str(uuid.uuid4())
    _deploy(client, tenant_a)
    _deploy(client, tenant_b)

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL) as conn:
        run_due_cycles(conn, SESSION, rising_frame)

    dash = client.get("/api/dashboard", headers=bearer(tenant_a)).json()
    assert dash["totals"]["active_count"] == 1  # B's deployment invisible
    assert dash["totals"]["active_capital"] == pytest.approx(100000.0)
    assert len(dash["deployments"]) == 1
    assert dash["events"], "cycle events appear in the merged feed"
    assert all("deployment_name" in e for e in dash["events"])


def test_repeated_failures_park_the_book_for_the_session(client: TestClient) -> None:
    # Without parking, a standing cause (archive hole, short-history index
    # entrant) is retried every POLL_SECONDS forever, writing an error
    # event each time and flooding the tenant's feed.
    tenant = str(uuid.uuid4())
    dep = _deploy(client, tenant)

    def always_fails(doc, session, held=frozenset()):  # type: ignore[no-untyped-def]
        raise RuntimeError("archive hole")

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL, autocommit=True) as conn:
        for _ in range(MAX_ATTEMPTS_PER_SESSION + 2):
            run_due_cycles(conn, SESSION, always_fails)

    detail = client.get(f"/api/deployments/{dep}", headers=bearer(tenant)).json()
    errors = [e for e in detail["events"] if e["kind"] == "error"]
    assert len(errors) == MAX_ATTEMPTS_PER_SESSION, "retries stop once the book is parked"
    # Parking consumes the session, so it must be visible: last_cycled alone
    # reads exactly like a healthy day with no trades.
    parked = [e for e in detail["events"] if e["kind"] == "halt" and "parked" in str(e["detail"].get("reason", ""))]
    assert parked, "a parked book says so on its own feed"
    assert detail["last_cycled"] == SESSION.isoformat()


def test_failed_deployment_retries_before_the_cap(client: TestClient) -> None:
    # A transient failure must not cost the session on the first attempt.
    tenant = str(uuid.uuid4())
    dep = _deploy(client, tenant)
    calls: list[int] = []

    def flaky_once(doc, session, held=frozenset()):  # type: ignore[no-untyped-def]
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("transient")
        return rising_frame(doc, session, held)

    assert DATABASE_URL is not None
    with db.connect(DATABASE_URL, autocommit=True) as conn:
        run_due_cycles(conn, SESSION, flaky_once)  # fails, stays due
        run_due_cycles(conn, SESSION, flaky_once)  # succeeds
        state = paper.load_state(conn, dep)
    assert state.last_updated == SESSION.isoformat()
