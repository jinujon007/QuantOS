"""Backtest request/status routes (AT-003).

POST snapshots the strategy's DSL doc immutably into the backtests row
(edits to the strategy never rewrite a finished backtest) and enqueues;
the worker picks it up via SKIP LOCKED. Data floor: the bhavcopy
archive starts 2024-07-01 (backfilled) — requests outside it fail
closed with a clear message.
"""

import uuid
from datetime import date, datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from algotrader.backend.adapters import backtests, db
from algotrader.backend.app.deps import Claims, Db

router = APIRouter(prefix="/api/backtests")

ARCHIVE_FLOOR = date(2024, 7, 1)
MIN_CAPITAL = 10_000.0
MAX_CAPITAL = 10_000_000.0
MAX_PENDING_PER_TENANT = 3


def _today_ist() -> date:
    """Market-local today. A UTC-hosted server would otherwise reject the
    last completed NSE session as "not in the past" until 05:30 IST."""
    return datetime.now(ZoneInfo("Asia/Kolkata")).date()


class BacktestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    strategy_id: str
    start_date: date
    end_date: date
    initial_capital: float = Field(ge=MIN_CAPITAL, le=MAX_CAPITAL)


def _uuid_or_404(value: str) -> str:
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise HTTPException(status_code=404, detail="not found") from None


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


@router.post("", status_code=201)
def request_backtest(body: BacktestRequest, claims: Claims, conn: Db) -> dict[str, Any]:
    strategy = db.get_strategy(conn, claims.tenant_id, _uuid_or_404(body.strategy_id))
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
    if body.end_date >= _today_ist():
        raise HTTPException(status_code=422, detail="End date must be in the past.")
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
    sid = _uuid_or_404(strategy_id) if strategy_id else None
    return [_summary(row) for row in backtests.list_backtests(conn, claims.tenant_id, sid)]


@router.get("/{backtest_id}")
def get_backtest(backtest_id: str, claims: Claims, conn: Db) -> dict[str, Any]:
    row = backtests.get_backtest(conn, claims.tenant_id, _uuid_or_404(backtest_id))
    if row is None:
        raise HTTPException(status_code=404, detail="backtest not found")
    return _detail(row)
