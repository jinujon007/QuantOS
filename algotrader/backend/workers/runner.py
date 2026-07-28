"""Backtest job execution (AT-003). Pure orchestration — the price
loader is injected so tests run on synthetic frames and production
wires the bhavcopy pipeline (`production_price_loader`)."""

import logging
from collections.abc import Sequence
from datetime import date
from typing import Any, Callable, Protocol

import pandas as pd
import psycopg

from algotrader.backend.adapters import backtests
from algotrader.backend.domain.backtest import run_backtest
from algotrader.backend.domain.dsl import StrategyDoc
from quantos_core.portfolio.costs import ZerodhaDeliveryCostModel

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


def production_price_loader(universe_store: _UniverseStore, provider: Any) -> PriceLoader:
    """Universe = PIT store's latest NIFTY500 snapshot (survivorship
    disclosure shipped with results, F §3.5)."""

    def load(doc: StrategyDoc, start: date, end: date) -> pd.DataFrame:
        tickers = universe_tickers(universe_store, doc, end)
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
