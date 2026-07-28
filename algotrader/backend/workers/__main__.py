"""Idle worker entry point (AT-000).

The Postgres job-queue loop lands in AT-003 (ADR-046). Until then this
process starts, logs that it is idle, and sleeps — so the compose
service wiring is real and testable without pretending to process jobs.
"""

import logging
import time

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("algotrader.worker")


def main() -> None:
    log.info("algotrader worker up - job loop lands in AT-003; idling")
    while True:  # pragma: no cover - trivial idle loop, replaced in AT-003
        time.sleep(60)


if __name__ == "__main__":
    main()
