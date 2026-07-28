"""One paper-trading day for one deployment (AT-006, ADR-048).

quantos_core's paper.run_cycle is NOT reused — it hardcodes the
operator's momentum policy (Friday-only rebalance, forced bear-regime
liquidation, single scalar stop, a regime input the bhavcopy path
cannot supply). This cycle honors the DSL schedule and risk block and
has no regime dependency.

Pure: kill-switch checks and persistence live in the worker (the
imperative shell); this function is the same session step the backtest
runs, plus same-day idempotence.
"""

from dataclasses import dataclass

import pandas as pd

from algotrader.backend.domain.dsl import StrategyDoc
from algotrader.backend.domain.schedule import evaluation_dates
from algotrader.backend.domain.session import apply_session
from quantos_core.portfolio.accounting import Fill
from quantos_core.portfolio.costs import CostModel
from quantos_core.portfolio.state import PortfolioState


@dataclass(frozen=True)
class CycleOutcome:
    state: PortfolioState
    fills: tuple[Fill, ...]
    value: float
    already_ran: bool


def run_dsl_cycle(
    state: PortfolioState,
    doc: StrategyDoc,
    closes: pd.DataFrame,
    *,
    costs: CostModel,
) -> CycleOutcome:
    """Apply the latest session in `closes` to the deployment's book.

    Same-day idempotence: if the state already carries this session date,
    return unchanged (a re-run must never double-fill — quantos_core
    paper-cycle invariant, preserved here).
    """
    ts = closes.index[-1]
    today = ts.strftime("%Y-%m-%d")
    if state.last_updated == today:
        return CycleOutcome(state=state, fills=(), value=0.0, already_ran=True)

    evaluation_day = ts in evaluation_dates(closes.index, doc)
    outcome = apply_session(state, doc, closes, ts, costs=costs, evaluation_day=evaluation_day)
    new_state = outcome.state.model_copy(update={"last_updated": today})
    return CycleOutcome(state=new_state, fills=outcome.fills, value=outcome.value, already_ran=False)
