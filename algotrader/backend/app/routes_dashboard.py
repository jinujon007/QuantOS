"""Dashboard aggregate (AT-007): everything the home screen needs in one
tenant-scoped call — deployment summaries, totals, merged activity."""

from typing import Any

from fastapi import APIRouter

from algotrader.backend.adapters import paper
from algotrader.backend.app.deps import Claims, Db

router = APIRouter(prefix="/api/dashboard")


@router.get("")
def dashboard(claims: Claims, conn: Db) -> dict[str, Any]:
    rows = paper.list_deployments(conn, claims.tenant_id)
    deployments: list[dict[str, Any]] = []
    total_value = 0.0
    total_capital = 0.0
    for row in rows:
        series = paper.equity_series(conn, claims.tenant_id, row.id)
        current = series[-1][1] if series else row.capital
        if row.status == "active":
            total_value += current
            total_capital += row.capital
        deployments.append(
            {
                "id": row.id,
                "name": row.name,
                "status": row.status,
                "capital": row.capital,
                "current_value": current,
                "last_cycled": row.last_cycled.isoformat() if row.last_cycled else None,
            }
        )
    return {
        "totals": {
            "active_value": round(total_value, 2),
            "active_capital": round(total_capital, 2),
            "pnl": round(total_value - total_capital, 2),
            "active_count": sum(1 for d in deployments if d["status"] == "active"),
        },
        "deployments": deployments,
        "events": paper.recent_events_across_deployments(conn, claims.tenant_id),
    }
