"""Nightly EOD fan-out: one dsl_cycle per active deployment (AT-006).

Trigger is DATA AVAILABILITY: a deployment is due when the archive
holds a session newer than its last_cycled date — so cycles run only
after the operator's daily bhavcopy fetch lands, and never on a
data-less day (fail-closed).

Isolation (ADR-048 recorded deviation from doc D rule 1): shared worker,
per-deployment try/except — one tenant's failure is recorded and alerted
on its own book and NEVER blocks the fan-out. State corruption is
impossible across tenants (per-deployment keyspaces).

Kill switches (checked before any state is touched, fail-closed):
platform switch halts everyone; the tenant switch halts one book.
"""

import logging
from datetime import date
from typing import Any, Callable

import pandas as pd
import psycopg

from algotrader.backend.adapters import paper
from algotrader.backend.domain.dsl import StrategyDoc
from algotrader.backend.domain.dsl_cycle import run_dsl_cycle
from quantos_core.portfolio.costs import ZerodhaDeliveryCostModel
from quantos_core.risk.kill_switch import KillSwitch

log = logging.getLogger("algotrader.worker")

# Loader returns the close frame ending at the session being cycled. The
# third argument is the book's current holdings: a ticker that has left the
# index still needs a price, or its exit order can never fill and the book
# values it at its entry price forever.
CycleFrameLoader = Callable[[StrategyDoc, date, frozenset[str]], pd.DataFrame]

MAX_ATTEMPTS_PER_SESSION = 3


def run_due_cycles(conn: psycopg.Connection[Any], session: date, frame_loader: CycleFrameLoader) -> int:
    """Cycle every due deployment for `session`. Returns cycles run."""
    platform_switch = KillSwitch(paper.KillSwitchRepository(conn, "platform"))
    if platform_switch.is_engaged():
        log.warning("platform kill switch engaged - no paper cycles run")
        return 0

    ran = 0
    for deployment_id, tenant_id in paper.due_deployments(conn, session):
        try:
            tenant_switch = KillSwitch(paper.KillSwitchRepository(conn, f"deployment:{deployment_id}"))
            if tenant_switch.is_engaged():
                paper.append_event(conn, deployment_id, tenant_id, "halt", {"reason": "kill switch engaged"})
                paper.mark_cycled(conn, deployment_id, session)
                continue

            row = paper.get_deployment(conn, tenant_id, deployment_id)
            assert row is not None  # listed as due a moment ago
            doc = StrategyDoc.model_validate(row.doc)
            state = paper.load_state(conn, deployment_id)
            closes = frame_loader(doc, session, frozenset(state.positions))
            outcome = run_dsl_cycle(state, doc, closes, costs=ZerodhaDeliveryCostModel())

            # State, its fills, and the cycled marker commit together: the
            # state carries the same-day idempotence key, so a crash between
            # them would suppress the retry AND lose the fills it reported.
            with conn.transaction():
                if not outcome.already_ran:
                    paper.save_state(conn, deployment_id, outcome.state)
                    for fill in outcome.fills:
                        paper.append_event(
                            conn,
                            deployment_id,
                            tenant_id,
                            "fill",
                            {
                                "side": fill.side,
                                "ticker": fill.ticker,
                                "shares": round(fill.shares, 6),
                                "price": fill.price,
                                "reason": fill.reason,
                            },
                        )
                    paper.append_event(
                        conn,
                        deployment_id,
                        tenant_id,
                        "cycle",
                        {"date": session.isoformat(), "value": round(outcome.value, 2)},
                    )
                paper.mark_cycled(conn, deployment_id, session)
            ran += 1
        except Exception as exc:  # noqa: BLE001 — tenant boundary: record, never block the fan-out
            # Event detail is tenant-readable: class name only, message to the log.
            log.exception("paper cycle failed for deployment %s", deployment_id)
            try:
                paper.append_event(conn, deployment_id, tenant_id, "error", {"error_type": type(exc).__name__})
                # A failure leaves the deployment due, so the poll loop retries
                # it every few seconds. A standing cause (an archive hole, a
                # short-history index entrant) would otherwise write tens of
                # thousands of error events a day and flood the activity feed.
                # After a few tries, park the book until the next session.
                if paper.failed_attempts_today(conn, deployment_id) >= MAX_ATTEMPTS_PER_SESSION:
                    log.error("deployment %s parked for %s after repeated failures", deployment_id, session)
                    # Parking consumes the session, so say so on the book's
                    # own feed: last_cycled alone would read exactly like a
                    # healthy day with no trades.
                    paper.append_event(
                        conn,
                        deployment_id,
                        tenant_id,
                        "halt",
                        {"reason": "parked after repeated failures", "session": session.isoformat()},
                    )
                    paper.mark_cycled(conn, deployment_id, session)
            except Exception:  # noqa: BLE001 — event write itself failed; logged above
                log.error("could not record error event for %s", deployment_id)
    return ran
