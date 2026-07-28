"""Backtest persistence + SKIP LOCKED job claiming (AT-003, ADR-046).

The backtests table IS the job queue: workers claim `queued` rows with
``FOR UPDATE SKIP LOCKED`` so concurrent workers never double-run a job.
All tenant-facing reads are keyed by user_id from the verified JWT.
"""

import json
from datetime import date, datetime
from typing import Any

import psycopg
from pydantic import BaseModel, ConfigDict


class BacktestRow(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    id: str
    strategy_id: str | None
    doc: dict[str, Any]
    status: str
    start_date: date
    end_date: date
    initial_capital: float
    requested_at: datetime
    finished_at: datetime | None
    metrics: dict[str, Any] | None
    equity: list[Any] | None
    trades: list[Any] | None
    error: str | None


_COLS = (
    "id, strategy_id, doc, status, start_date, end_date, initial_capital, "
    "requested_at, finished_at, metrics, equity, trades, error"
)


def _to_row(row: tuple[Any, ...]) -> BacktestRow:
    return BacktestRow(
        id=str(row[0]),
        strategy_id=str(row[1]) if row[1] else None,
        doc=row[2],
        status=row[3],
        start_date=row[4],
        end_date=row[5],
        initial_capital=float(row[6]),
        requested_at=row[7],
        finished_at=row[8],
        metrics=row[9],
        equity=row[10],
        trades=row[11],
        error=row[12],
    )


def enqueue(
    conn: psycopg.Connection[Any],
    tenant_id: str,
    strategy_id: str | None,
    doc: dict[str, Any],
    start_date: date,
    end_date: date,
    initial_capital: float,
) -> BacktestRow:
    with conn.transaction():
        row = conn.execute(
            "INSERT INTO backtests (user_id, strategy_id, doc, start_date, end_date, initial_capital) "
            f"VALUES (%s, %s, %s, %s, %s, %s) RETURNING {_COLS}",
            (tenant_id, strategy_id, json.dumps(doc), start_date, end_date, initial_capital),
        ).fetchone()
    assert row is not None
    return _to_row(row)


def pending_count(conn: psycopg.Connection[Any], tenant_id: str) -> int:
    row = conn.execute(
        "SELECT count(*) FROM backtests WHERE user_id = %s AND status IN ('queued', 'running')",
        (tenant_id,),
    ).fetchone()
    return int(row[0]) if row else 0


def get_backtest(conn: psycopg.Connection[Any], tenant_id: str, backtest_id: str) -> BacktestRow | None:
    row = conn.execute(
        f"SELECT {_COLS} FROM backtests WHERE user_id = %s AND id = %s",
        (tenant_id, backtest_id),
    ).fetchone()
    return _to_row(row) if row else None


def list_backtests(conn: psycopg.Connection[Any], tenant_id: str, strategy_id: str | None = None) -> list[BacktestRow]:
    if strategy_id is not None:
        rows = conn.execute(
            f"SELECT {_COLS} FROM backtests WHERE user_id = %s AND strategy_id = %s "
            "ORDER BY requested_at DESC LIMIT 50",
            (tenant_id, strategy_id),
        ).fetchall()
    else:
        rows = conn.execute(
            f"SELECT {_COLS} FROM backtests WHERE user_id = %s ORDER BY requested_at DESC LIMIT 50",
            (tenant_id,),
        ).fetchall()
    return [_to_row(r) for r in rows]


# ── worker side ──────────────────────────────────────────────────────────


def claim_next(conn: psycopg.Connection[Any]) -> tuple[str, str] | None:
    """Claim the oldest queued backtest. Returns (id, user_id) or None.

    SELECT ... FOR UPDATE SKIP LOCKED inside a transaction: a row claimed
    by one worker is invisible to the others until commit, and the commit
    flips it to 'running'.
    """
    with conn.transaction():
        row = conn.execute(
            "SELECT id, user_id FROM backtests WHERE status = 'queued' "
            "ORDER BY requested_at LIMIT 1 FOR UPDATE SKIP LOCKED"
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE backtests SET status = 'running', started_at = now() WHERE id = %s",
            (row[0],),
        )
        return str(row[0]), str(row[1])


STALE_RUNNING_MINUTES = 30


def requeue_stale(conn: psycopg.Connection[Any]) -> int:
    """Return jobs orphaned by a dead worker to the queue.

    ``claim_next`` commits 'running' before execution, so a worker killed
    mid-job leaves a row nothing will ever claim, complete, or fail — the
    user watches a spinner forever. Anything still 'running' well past the
    longest plausible backtest is assumed orphaned.
    """
    with conn.transaction():
        result = conn.execute(
            "UPDATE backtests SET status = 'queued', started_at = NULL "
            "WHERE status = 'running' AND started_at < now() - %s::interval",
            (f"{STALE_RUNNING_MINUTES} minutes",),
        )
        return result.rowcount


def load_claimed(conn: psycopg.Connection[Any], backtest_id: str) -> BacktestRow | None:
    row = conn.execute(f"SELECT {_COLS} FROM backtests WHERE id = %s", (backtest_id,)).fetchone()
    return _to_row(row) if row else None


def complete(
    conn: psycopg.Connection[Any],
    backtest_id: str,
    metrics: dict[str, Any],
    equity: list[Any],
    trades: list[Any],
) -> None:
    with conn.transaction():
        conn.execute(
            "UPDATE backtests SET status = 'done', finished_at = now(), "
            "metrics = %s, equity = %s, trades = %s WHERE id = %s",
            (json.dumps(metrics), json.dumps(equity), json.dumps(trades), backtest_id),
        )


def fail(conn: psycopg.Connection[Any], backtest_id: str, error: str) -> None:
    with conn.transaction():
        conn.execute(
            "UPDATE backtests SET status = 'failed', finished_at = now(), error = %s WHERE id = %s",
            (error[:2000], backtest_id),
        )
