"""Backtest job execution (AT-003). Pure orchestration — the price
loader is injected so tests run on synthetic frames and production
wires the bhavcopy pipeline (`production_price_loader`)."""

import logging
from collections.abc import Sequence
from datetime import date
from pathlib import Path
from typing import Any, Callable, Protocol

import pandas as pd
import psycopg

from algotrader.backend.adapters import backtests
from algotrader.backend.adapters.archive import symbols_trading_on, symbols_with_unpriceable_actions
from algotrader.backend.domain.backtest import run_backtest
from algotrader.backend.domain.dsl import StrategyDoc
from quantos_core.portfolio.costs import ZerodhaDeliveryCostModel
from quantos_core.utils.trading_calendar import sessions_between

log = logging.getLogger("algotrader.worker")

PriceLoader = Callable[[StrategyDoc, date, date], pd.DataFrame]


class _UniverseStore(Protocol):
    def get_universe(self, as_of: date) -> Sequence[str]: ...


def universe_tickers(universe_store: _UniverseStore, doc: StrategyDoc, as_of: date) -> list[str]:
    """The doc's universe as of a date, in bhavcopy symbol form.

    The PIT store keeps tickers in the yfinance form the snapshots were
    built with ("RELIANCE.NS"); bhavcopy publishes bare NSE symbols. Left
    unnormalized, every symbol misses and the quality gate rejects the
    whole frame. NIFTY50/100 need index membership data that does not
    exist yet — fail closed, never guess.
    """
    if doc.universe.index != "NIFTY500":
        raise ValueError(
            f"universe {doc.universe.index} needs index membership data "
            "not yet archived; NIFTY500 is the supported universe"
        )
    symbols = [str(t).removesuffix(".NS") for t in universe_store.get_universe(as_of)]
    # NSE's DUMMY* scrips are placeholders it creates during a restructuring
    # (DUMMYVEDL1..4 for the Vedanta demerger); they carry no trading
    # sessions, so leaving them in fails the whole frame's quality gate.
    return [s for s in symbols if not s.startswith("DUMMY")]


def tradeable_from(archive_dir: Path, pr_dir: Path, symbols: list[str], sessions: list[date]) -> list[str]:
    """The window's honestly-priceable universe members.

    Two exclusions, both forced by applying today's index membership to a
    past window:
    - members that had not listed at the window's start have no close, and
      the frame's quality gate rejects any hole;
    - members with a demerger, buy-back or rights issue inside the window
      have a price jump the engine refuses to adjust for, because NSE's
      record does not state the factor.

    Either one would otherwise fail the entire backtest. Narrowing the
    universe is the survivorship trade-off F §3.5 already discloses; the
    alternative is serving prices we know are wrong.
    """
    trading = symbols_trading_on(archive_dir, sessions[0])
    if not trading:  # session not archived — let the loader raise its own error
        return symbols
    unpriceable = symbols_with_unpriceable_actions(pr_dir, sessions)
    return [s for s in symbols if s in trading and s not in unpriceable]


def production_price_loader(
    universe_store: _UniverseStore, provider: Any, archive_dir: Path, pr_dir: Path
) -> PriceLoader:
    """Universe = PIT store's latest NIFTY500 snapshot (survivorship
    disclosure shipped with results, F §3.5)."""

    def load(doc: StrategyDoc, start: date, end: date) -> pd.DataFrame:
        tickers = universe_tickers(universe_store, doc, end)
        sessions = sessions_between(start, end)
        if sessions:
            tickers = tradeable_from(archive_dir, pr_dir, tickers, sessions)
        frame: pd.DataFrame = provider.get_prices(tickers, start, end)
        return frame

    return load


def execute_one(conn: psycopg.Connection[Any], price_loader: PriceLoader) -> bool:
    """Claim and run one queued backtest. Returns False when queue empty."""
    claimed = backtests.claim_next(conn)
    if claimed is None:
        return False
    backtest_id, _user_id = claimed
    try:
        row = backtests.load_claimed(conn, backtest_id)
        if row is None:  # claimed a moment ago; only a concurrent delete explains this
            raise LookupError(f"claimed backtest {backtest_id} vanished")
        doc = StrategyDoc.model_validate(row.doc)
        closes = price_loader(doc, row.start_date, row.end_date)
        result = run_backtest(
            doc,
            closes,
            initial_capital=row.initial_capital,
            costs=ZerodhaDeliveryCostModel(),
        )
        backtests.complete(
            conn,
            backtest_id,
            metrics=result.metrics,
            equity=[list(point) for point in result.equity_curve],
            trades=[trade.__dict__ for trade in result.trades],
        )
        log.info("backtest %s done: %s", backtest_id, result.metrics)
    except Exception as exc:  # noqa: BLE001 — job boundary: record + alert, never crash the worker
        # The stored reason is tenant-readable (routes_backtests._summary),
        # so only the exception class goes to the database; the message and
        # traceback — server paths, SQL, operator instructions — stay in the log.
        log.exception("backtest %s failed", backtest_id)
        backtests.fail(conn, backtest_id, type(exc).__name__)
    return True
