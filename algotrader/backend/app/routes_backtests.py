"""Backtest request/status routes (AT-003).

POST snapshots the strategy's DSL doc immutably into the backtests row
(edits to the strategy never rewrite a finished backtest) and enqueues;
the worker picks it up via SKIP LOCKED. Data floor: the bhavcopy
archive starts 2024-07-01 (backfilled) — requests outside it fail
closed with a clear message.
"""

from datetime import date
from pathlib import Path
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from algotrader.backend.adapters import backtests, db
from algotrader.backend.adapters.archive import latest_archived_session
from algotrader.backend.app.deps import MAX_CAPITAL, MIN_CAPITAL, Claims, Db, uuid_or_404

router = APIRouter(prefix="/api/backtests")

ARCHIVE_FLOOR = date(2024, 7, 1)
_ARCHIVE_DIR = Path(__file__).resolve().parents[3] / "data" / "bhavcopy"
MAX_PENDING_PER_TENANT = 3


class BacktestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_id: str
    start_date: date
    end_date: date
    initial_capital: float = Field(ge=MIN_CAPITAL, le=MAX_CAPITAL)


def _summary(row: backtests.BacktestRow) -> dict[str, Any]:
    return {
        "id": row.id,
        "strategy_id": row.strategy_id,
        "strategy_name": row.doc.get("name"),
        "status": row.status,
        "start_date": row.start_date.isoformat(),
        "end_date": row.end_date.isoformat(),
        "initial_capital": row.initial_capital,
        "requested_at": row.requested_at.isoformat(),
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
        "metrics": row.metrics,
        "error": row.error,
    }


def _detail(row: backtests.BacktestRow) -> dict[str, Any]:
    return {**_summary(row), "doc": row.doc, "equity": row.equity, "trades": row.trades}


@router.get("/coverage")
def coverage(claims: Claims) -> dict[str, str]:
    """The date window that actually has price data.

    The archive lags the calendar (weekends, holidays, and the operator's
    fetch cadence), so a form defaulting "to" to yesterday queues a backtest
    that can only fail. The UI bounds its date pickers with this instead.
    """
    latest = latest_archived_session(_ARCHIVE_DIR)
    if latest is None:
        raise HTTPException(status_code=503, detail="price archive unavailable")
    return {"start": ARCHIVE_FLOOR.isoformat(), "end": latest.isoformat()}


@router.post("", status_code=201)
def request_backtest(body: BacktestRequest, claims: Claims, conn: Db) -> dict[str, Any]:
    strategy = db.get_strategy(conn, claims.tenant_id, uuid_or_404(body.strategy_id))
    if strategy is None:
        raise HTTPException(status_code=404, detail="strategy not found")
    if strategy.doc.get("universe", {}).get("index") != "NIFTY500":
        raise HTTPException(
            status_code=422,
            detail="Only the Nifty 500 universe can be backtested right now.",
        )
    if body.start_date < ARCHIVE_FLOOR:
        raise HTTPException(
            status_code=422,
            detail=f"Price history starts {ARCHIVE_FLOOR.isoformat()} — pick a later start date.",
        )
    if body.end_date <= body.start_date:
        raise HTTPException(status_code=422, detail="End date must be after the start date.")
    # The archive is the authority on how far back a backtest can end: it
    # holds only sessions NSE has actually published, so it rules out future
    # dates and today's not-yet-closed session without a clock at all. A
    # separate "must be in the past" rule would contradict it whenever the
    # day's bhavcopy has already landed.
    archived_through = latest_archived_session(_ARCHIVE_DIR)
    if archived_through is None:
        raise HTTPException(status_code=503, detail="Price data is unavailable right now.")
    if body.end_date > archived_through:
        raise HTTPException(
            status_code=422,
            detail=f"Price data currently runs to {archived_through.isoformat()} — pick an earlier end date.",
        )
    if backtests.pending_count(conn, claims.tenant_id) >= MAX_PENDING_PER_TENANT:
        # One shared worker serves every tenant, and it drains this queue
        # before running the EOD paper cycles: an unbounded backlog from one
        # tenant would silently stop every other tenant's book from cycling.
        raise HTTPException(
            status_code=429,
            detail="You already have backtests waiting. Let those finish first.",
        )

    row = backtests.enqueue(
        conn,
        claims.tenant_id,
        strategy.id,
        strategy.doc,
        body.start_date,
        body.end_date,
        body.initial_capital,
    )
    db.append_audit(conn, claims.tenant_id, "backtest.requested", {"backtest_id": row.id})
    return _summary(row)


@router.get("")
def list_backtests(claims: Claims, conn: Db, strategy_id: str | None = None) -> list[dict[str, Any]]:
    sid = uuid_or_404(strategy_id) if strategy_id else None
    return [_summary(row) for row in backtests.list_backtests(conn, claims.tenant_id, sid)]


@router.get("/{backtest_id}")
def get_backtest(backtest_id: str, claims: Claims, conn: Db) -> dict[str, Any]:
    row = backtests.get_backtest(conn, claims.tenant_id, uuid_or_404(backtest_id))
    if row is None:
        raise HTTPException(status_code=404, detail="backtest not found")
    return _detail(row)
