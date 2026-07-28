"""Worker entry point: poll the Postgres-backed queue (AT-003, ADR-046).

Wiring happens here (composition root, no DI framework — Constitution
Part III): bhavcopy provider + PIT universe store + DB from env.
"""

import logging
import time
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from algotrader.backend.adapters import backtests, db
from algotrader.backend.adapters.archive import latest_archived_session
from algotrader.backend.app.config import load_settings
from algotrader.backend.domain.dsl import StrategyDoc
from algotrader.backend.workers.paper_cycle import run_due_cycles
from algotrader.backend.workers.runner import (
    execute_one,
    production_price_loader,
    tradeable_from,
    universe_tickers,
)
from quantos_core.data.bhavcopy_prices import BhavcopyPriceProvider
from quantos_core.data.provider import Ticker
from quantos_core.data.universe_store import SqliteUniverseStore
from quantos_core.utils.trading_calendar import sessions_between

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("algotrader.worker")

POLL_SECONDS = 2.0
MAX_JOBS_PER_POLL = 20
REPO = Path(__file__).resolve().parents[3]


def main() -> None:
    settings = load_settings()
    if settings.database_url is None:
        raise SystemExit("ALGOTRADER_DATABASE_URL is required for the worker (fail-closed)")
    provider = BhavcopyPriceProvider(
        archive_dir=REPO / "data" / "bhavcopy",
        pr_dir=REPO / "data" / "nse_pr",
    )
    archive_dir = REPO / "data" / "bhavcopy"
    pr_dir = REPO / "data" / "nse_pr"
    store = SqliteUniverseStore(REPO / "data" / "universe_pit.db")
    loader = production_price_loader(store, provider, archive_dir, pr_dir)

    # Cycle frames need indicator warm-up history behind the session:
    # max period 100 trading days ≈ 150 calendar days + margin. Held tickers
    # are added to the universe: one that has since left the index still
    # needs a price, or its exit can never fill (C-6). Members that were not
    # trading at the start of the warm-up window are dropped, exactly as in
    # a backtest — one recent listing must not fail the whole cycle.
    def cycle_frame_loader(doc: StrategyDoc, session: date, held: frozenset[str]) -> pd.DataFrame:
        start = session - timedelta(days=220)
        sessions = sessions_between(start, session)
        names = sorted(set(universe_tickers(store, doc, session)) | held)
        if sessions:
            names = tradeable_from(archive_dir, pr_dir, names, sessions)
        frame: pd.DataFrame = provider.get_prices([Ticker(t) for t in names], start, session)
        return frame

    log.info("algotrader worker up - polling backtest queue every %.0fs", POLL_SECONDS)
    while True:
        try:
            with db.connect(settings.database_url, autocommit=True) as conn:
                orphaned = backtests.requeue_stale(conn)
                if orphaned:
                    log.warning("requeued %d backtest(s) orphaned by a dead worker", orphaned)
                # Bounded drain: an unbounded queue must never starve the EOD
                # paper cycles, which are the deployments' only heartbeat.
                for _ in range(MAX_JOBS_PER_POLL):
                    if not execute_one(conn, loader):
                        break
                session = latest_archived_session(REPO / "data" / "bhavcopy")
                if session is not None:
                    run_due_cycles(conn, session, cycle_frame_loader)
        except Exception as exc:  # noqa: BLE001 — connection-level: log + alert path, keep polling
            log.error("worker loop error: %s", exc)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
