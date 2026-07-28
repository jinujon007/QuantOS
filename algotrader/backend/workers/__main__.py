"""Worker entry point: poll the Postgres-backed queue (AT-003, ADR-046).

Wiring happens here (composition root, no DI framework — Constitution
Part III): bhavcopy provider + PIT universe store + DB from env.
"""

import logging
import time
from pathlib import Path

from algotrader.backend.adapters import db
from algotrader.backend.app.config import load_settings
from algotrader.backend.workers.runner import execute_one, production_price_loader
from quantos_core.data.bhavcopy_prices import BhavcopyPriceProvider
from quantos_core.data.universe_store import SqliteUniverseStore

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("algotrader.worker")

POLL_SECONDS = 2.0
REPO = Path(__file__).resolve().parents[3]


def main() -> None:
    settings = load_settings()
    if settings.database_url is None:
        raise SystemExit("ALGOTRADER_DATABASE_URL is required for the worker (fail-closed)")
    provider = BhavcopyPriceProvider(
        archive_dir=REPO / "data" / "bhavcopy",
        pr_dir=REPO / "data" / "nse_pr",
    )
    store = SqliteUniverseStore(REPO / "data" / "universe_pit.db")
    loader = production_price_loader(store, provider)
    log.info("algotrader worker up - polling backtest queue every %.0fs", POLL_SECONDS)
    while True:
        try:
            with db.connect(settings.database_url) as conn:
                while execute_one(conn, loader):
                    pass  # drain the queue before sleeping
        except Exception as exc:  # noqa: BLE001 — connection-level: log + alert path, keep polling
            log.error("worker loop error: %s", exc)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
