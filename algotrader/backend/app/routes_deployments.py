"""Paper deployment routes (AT-006).

Deploy snapshots the strategy's DSL doc; Stop engages the tenant kill
switch and marks the deployment stopped in one transaction. Cross-tenant
access is a 404 (no existence oracle, ADR-047).
"""

import uuid
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from algotrader.backend.adapters import db, paper
from algotrader.backend.app.deps import Claims, Db

router = APIRouter(prefix="/api/deployments")

MIN_CAPITAL = 10_000.0
MAX_CAPITAL = 10_000_000.0


class DeployRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_id: str
    capital: float = Field(ge=MIN_CAPITAL, le=MAX_CAPITAL)


def _uuid_or_404(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="not found") from None


def _summary(row: paper.DeploymentRow, last_value: float | None) -> dict[str, Any]:
    return {
        "id": row.id,
        "strategy_id": row.strategy_id,
        "name": row.name,
        "status": row.status,
        "capital": row.capital,
        "current_value": last_value if last_value is not None else row.capital,
        "last_cycled": row.last_cycled.isoformat() if row.last_cycled else None,
        "created_at": row.created_at.isoformat(),
    }


@router.post("", status_code=201)
def deploy(body: DeployRequest, claims: Claims, conn: Db) -> dict[str, Any]:
    strategy = db.get_strategy(conn, claims.tenant_id, _uuid_or_404(body.strategy_id))
    if strategy is None:
        raise HTTPException(status_code=404, detail="strategy not found")
    if strategy.doc.get("universe", {}).get("index") != "NIFTY500":
        raise HTTPException(
            status_code=422,
            detail="Only the Nifty 500 universe can be paper traded right now.",
        )
    row = paper.create_deployment(conn, claims.tenant_id, strategy.id, strategy.name, strategy.doc, body.capital)
    db.append_audit(conn, claims.tenant_id, "deployment.created", {"deployment_id": row.id})
    return _summary(row, None)


@router.get("")
def list_deployments(claims: Claims, conn: Db) -> list[dict[str, Any]]:
    rows = paper.list_deployments(conn, claims.tenant_id)
    out: list[dict[str, Any]] = []
    for row in rows:
        series = paper.equity_series(conn, claims.tenant_id, row.id)
        out.append(_summary(row, series[-1][1] if series else None))
    return out


@router.get("/{deployment_id}")
def get_deployment(deployment_id: str, claims: Claims, conn: Db) -> dict[str, Any]:
    row = paper.get_deployment(conn, claims.tenant_id, _uuid_or_404(deployment_id))
    if row is None:
        raise HTTPException(status_code=404, detail="deployment not found")
    state = paper.load_state(conn, row.id)
    series = paper.equity_series(conn, claims.tenant_id, row.id)
    return {
        **_summary(row, series[-1][1] if series else None),
        "cash": state.cash,
        "positions": [
            {"ticker": t, "shares": p.shares, "entry_price": p.entry_price} for t, p in sorted(state.positions.items())
        ],
        "pending_orders": [
            {"side": o.side, "ticker": o.ticker, "reason": o.reason, "queued_on": o.queued_on} for o in state.pending
        ],
        "equity": series,
        "events": paper.list_events(conn, claims.tenant_id, row.id),
    }


@router.post("/{deployment_id}/stop")
def stop(deployment_id: str, claims: Claims, conn: Db) -> dict[str, Any]:
    resolved = _uuid_or_404(deployment_id)
    row = paper.get_deployment(conn, claims.tenant_id, resolved)
    if row is None:
        raise HTTPException(status_code=404, detail="deployment not found")
    # The adapter's guarded UPDATE is the authority on "was it still active?":
    # a status read here would let two concurrent stops both pass and both
    # append a halt event for one actual stop.
    if not paper.stop_deployment(conn, claims.tenant_id, resolved):
        raise HTTPException(status_code=409, detail="already stopped")
    paper.append_event(conn, resolved, claims.tenant_id, "halt", {"reason": "stopped by user"})
    db.append_audit(conn, claims.tenant_id, "deployment.stopped", {"deployment_id": resolved})
    refreshed = paper.get_deployment(conn, claims.tenant_id, resolved)
    assert refreshed is not None
    return _summary(refreshed, None)
