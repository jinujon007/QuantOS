"""Paper-trading persistence (AT-006, ADR-048).

- ``KillSwitchRepository``: quantos_core ``Repository[KillSwitchState]``
  over the kill_switches table, one keyspace per scope. For a
  PROVISIONED deployment a missing row raises StorageError — which
  ``KillSwitch.is_engaged()`` already treats as engaged (fail-closed),
  never a silent disengage.
- ``load_state``/``save_state``: PortfolioState jsonb per deployment.
- deployments CRUD + append-only paper_events (in-app notifications).
"""

import json
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

import psycopg
from pydantic import BaseModel, ConfigDict

from quantos_core.portfolio.state import PortfolioState
from quantos_core.risk.kill_switch import KillSwitchState
from quantos_core.storage.errors import StorageError


class KillSwitchRepository:
    """Repository[KillSwitchState] for one scope ('platform' or
    'deployment:<id>'). The entity id inside the keyspace is always the
    class's own 'global' — scoping lives here, not in KillSwitch
    (its _SWITCH_ID is hardcoded; ADR-048)."""

    def __init__(self, conn: psycopg.Connection[Any], scope: str) -> None:
        self._conn = conn
        self._scope = scope

    def get(self, entity_id: str) -> KillSwitchState:
        try:
            row = self._conn.execute(
                "SELECT engaged, reason FROM kill_switches WHERE scope = %s", (self._scope,)
            ).fetchone()
        except psycopg.Error as exc:
            raise StorageError(f"kill switch read failed for {self._scope}") from exc
        if row is None:
            # Provisioning always creates the row; absence is corruption.
            raise StorageError(f"kill switch row missing for provisioned scope {self._scope}")
        return KillSwitchState(id=entity_id, engaged=row[0], reason=row[1])

    def save(self, entity: KillSwitchState) -> None:
        try:
            with self._conn.transaction():
                self._conn.execute(
                    "INSERT INTO kill_switches (scope, engaged, reason, updated_at) "
                    "VALUES (%s, %s, %s, now()) "
                    "ON CONFLICT (scope) DO UPDATE SET engaged = EXCLUDED.engaged, "
                    "reason = EXCLUDED.reason, updated_at = now()",
                    (self._scope, entity.engaged, entity.reason),
                )
        except psycopg.Error as exc:
            raise StorageError(f"kill switch write failed for {self._scope}") from exc

    def query(self, filter: Mapping[str, object]) -> list[KillSwitchState]:
        raise StorageError("kill switch repository supports get/save only")


class DeploymentRow(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    strategy_id: str | None
    name: str
    doc: dict[str, Any]
    status: str
    capital: float
    last_cycled: date | None
    created_at: datetime
    stopped_at: datetime | None


_COLS = "id, strategy_id, name, doc, status, capital, last_cycled, created_at, stopped_at"


def _to_row(row: tuple[Any, ...]) -> DeploymentRow:
    return DeploymentRow(
        id=str(row[0]),
        strategy_id=str(row[1]) if row[1] else None,
        name=row[2],
        doc=row[3],
        status=row[4],
        capital=float(row[5]),
        last_cycled=row[6],
        created_at=row[7],
        stopped_at=row[8],
    )


def create_deployment(
    conn: psycopg.Connection[Any],
    tenant_id: str,
    strategy_id: str | None,
    name: str,
    doc: dict[str, Any],
    capital: float,
) -> DeploymentRow:
    """Provisioning is atomic: deployment + kill-switch row + initial
    PortfolioState land in one transaction (ADR-048 absence semantics)."""
    with conn.transaction():
        row = conn.execute(
            "INSERT INTO deployments (user_id, strategy_id, name, doc, capital) "
            f"VALUES (%s, %s, %s, %s, %s) RETURNING {_COLS}",
            (tenant_id, strategy_id, name, json.dumps(doc), capital),
        ).fetchone()
        assert row is not None
        deployment_id = str(row[0])
        conn.execute(
            "INSERT INTO kill_switches (scope, engaged, reason) VALUES (%s, false, 'provisioned')",
            (f"deployment:{deployment_id}",),
        )
        initial = PortfolioState(
            id=deployment_id,
            cash=capital,
            positions={},
            pending=[],
            # Market-local: a UTC-hosted server would stamp yesterday's date
            # on books opened before 05:30 IST.
            start_date=datetime.now(ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d"),
            last_updated="",
            last_rebalance_date="",
        )
        conn.execute(
            "INSERT INTO paper_states (deployment_id, user_id, state) VALUES (%s, %s, %s)",
            (deployment_id, tenant_id, initial.model_dump_json()),
        )
    return _to_row(row)


def get_deployment(conn: psycopg.Connection[Any], tenant_id: str, deployment_id: str) -> DeploymentRow | None:
    row = conn.execute(
        f"SELECT {_COLS} FROM deployments WHERE user_id = %s AND id = %s",
        (tenant_id, deployment_id),
    ).fetchone()
    return _to_row(row) if row else None


def list_deployments(conn: psycopg.Connection[Any], tenant_id: str) -> list[DeploymentRow]:
    rows = conn.execute(
        f"SELECT {_COLS} FROM deployments WHERE user_id = %s ORDER BY created_at DESC",
        (tenant_id,),
    ).fetchall()
    return [_to_row(r) for r in rows]


def stop_deployment(conn: psycopg.Connection[Any], tenant_id: str, deployment_id: str) -> bool:
    """Stop = engage the tenant kill switch AND mark stopped, atomically."""
    with conn.transaction():
        cursor = conn.execute(
            "UPDATE deployments SET status = 'stopped', stopped_at = now() "
            "WHERE user_id = %s AND id = %s AND status = 'active'",
            (tenant_id, deployment_id),
        )
        if cursor.rowcount != 1:
            return False
        conn.execute(
            "UPDATE kill_switches SET engaged = true, reason = 'stopped by user', updated_at = now() WHERE scope = %s",
            (f"deployment:{deployment_id}",),
        )
    return True


def due_deployments(conn: psycopg.Connection[Any], session: date) -> list[tuple[str, str]]:
    """(id, user_id) of active deployments not yet cycled for `session`."""
    rows = conn.execute(
        "SELECT id, user_id FROM deployments WHERE status = 'active' "
        "AND (last_cycled IS NULL OR last_cycled < %s) ORDER BY created_at",
        (session,),
    ).fetchall()
    return [(str(r[0]), str(r[1])) for r in rows]


def mark_cycled(conn: psycopg.Connection[Any], deployment_id: str, session: date) -> None:
    with conn.transaction():
        conn.execute("UPDATE deployments SET last_cycled = %s WHERE id = %s", (session, deployment_id))


def load_state(conn: psycopg.Connection[Any], deployment_id: str) -> PortfolioState:
    row = conn.execute("SELECT state FROM paper_states WHERE deployment_id = %s", (deployment_id,)).fetchone()
    if row is None:
        raise StorageError(f"paper state missing for provisioned deployment {deployment_id}")
    return PortfolioState.model_validate(row[0])


def save_state(conn: psycopg.Connection[Any], deployment_id: str, state: PortfolioState) -> None:
    with conn.transaction():
        conn.execute(
            "UPDATE paper_states SET state = %s, updated_at = now() WHERE deployment_id = %s",
            (state.model_dump_json(), deployment_id),
        )


def append_event(
    conn: psycopg.Connection[Any],
    deployment_id: str,
    tenant_id: str,
    kind: str,
    detail: dict[str, Any],
) -> None:
    with conn.transaction():
        conn.execute(
            "INSERT INTO paper_events (deployment_id, user_id, kind, detail) VALUES (%s, %s, %s, %s)",
            (deployment_id, tenant_id, kind, json.dumps(detail)),
        )


def failed_attempts_today(conn: psycopg.Connection[Any], deployment_id: str) -> int:
    """Error events recorded for this deployment since midnight IST.

    The trailing ``AT TIME ZONE`` converts the truncated local timestamp
    back to an instant. Without it the naive value is read as UTC, putting
    the threshold at 05:30 IST — in the future between midnight and 05:30,
    where the count is always zero and nothing is ever parked.
    """
    row = conn.execute(
        "SELECT count(*) FROM paper_events WHERE deployment_id = %s AND kind = 'error' "
        "AND at >= date_trunc('day', now() AT TIME ZONE 'Asia/Kolkata') AT TIME ZONE 'Asia/Kolkata'",
        (deployment_id,),
    ).fetchone()
    return int(row[0]) if row else 0


def list_events(
    conn: psycopg.Connection[Any], tenant_id: str, deployment_id: str, limit: int = 50
) -> list[dict[str, Any]]:
    rows = conn.execute(
        "SELECT at, kind, detail FROM paper_events "
        "WHERE user_id = %s AND deployment_id = %s ORDER BY at DESC, id DESC LIMIT %s",
        (tenant_id, deployment_id, limit),
    ).fetchall()
    return [{"at": r[0].isoformat(), "kind": r[1], "detail": r[2]} for r in rows]


def equity_series(conn: psycopg.Connection[Any], tenant_id: str, deployment_id: str) -> list[tuple[str, float]]:
    rows = conn.execute(
        "SELECT detail FROM paper_events WHERE user_id = %s AND deployment_id = %s AND kind = 'cycle' ORDER BY at",
        (tenant_id, deployment_id),
    ).fetchall()
    return [(r[0]["date"], float(r[0]["value"])) for r in rows if "value" in r[0]]


def recent_events_across_deployments(
    conn: psycopg.Connection[Any], tenant_id: str, limit: int = 20
) -> list[dict[str, Any]]:
    """Merged activity feed for the dashboard — newest first, with the
    deployment name joined in so the feed reads standalone."""
    rows = conn.execute(
        "SELECT e.at, e.kind, e.detail, e.deployment_id, d.name "
        "FROM paper_events e JOIN deployments d ON d.id = e.deployment_id "
        "WHERE e.user_id = %s ORDER BY e.at DESC, e.id DESC LIMIT %s",
        (tenant_id, limit),
    ).fetchall()
    return [
        {
            "at": r[0].isoformat(),
            "kind": r[1],
            "detail": r[2],
            "deployment_id": str(r[3]),
            "deployment_name": r[4],
        }
        for r in rows
    ]
