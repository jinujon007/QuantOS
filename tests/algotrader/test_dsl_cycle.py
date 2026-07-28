"""One paper-trading day for one deployment (AT-006).

The same-day guard is the last line of defence against double-filling a
real book: the worker's mark_cycled normally keeps a cycled deployment
out of the due list, so this guard only fires in the window the guard
exists for — a crash after the state was saved but before the marker
landed. No Postgres needed; this is pure.
"""

import pandas as pd

from algotrader.backend.domain.dsl import StrategyDoc
from algotrader.backend.domain.dsl_cycle import run_dsl_cycle
from quantos_core.portfolio.costs import ZerodhaDeliveryCostModel
from quantos_core.portfolio.state import PortfolioState

COSTS = ZerodhaDeliveryCostModel()

DOC = StrategyDoc.model_validate(
    {
        "dsl_version": "1.0",
        "name": "always in",
        "universe": {"source": "pit_index", "index": "NIFTY500"},
        "entry": {"all": [{"left": {"price": True}, "op": ">", "right": {"indicator": {"type": "SMA", "period": 3}}}]},
        "exit": {"any": [{"left": {"price": True}, "op": "<", "right": {"indicator": {"type": "SMA", "period": 3}}}]},
        "risk": {
            "stop_loss_pct": 0.1,
            "target_pct": None,
            "position_sizing": {"method": "equal_weight", "max_positions": 10},
            "max_deployed_pct": 1.0,
        },
        "schedule": {"frequency": "daily", "days": ["MON", "TUE", "WED", "THU", "FRI"]},
    }
)


def frame() -> pd.DataFrame:
    index = pd.bdate_range(end="2026-07-24", periods=6)
    return pd.DataFrame({"AAA": [10.0, 10.0, 10.0, 13.0, 13.5, 14.0]}, index=index)


def fresh_state() -> PortfolioState:
    return PortfolioState(
        id="dep-1",
        cash=100_000.0,
        positions={},
        pending=[],
        start_date="2026-07-01",
        last_updated="",
        last_rebalance_date="",
    )


def test_first_cycle_runs_and_stamps_the_session() -> None:
    outcome = run_dsl_cycle(fresh_state(), DOC, frame(), costs=COSTS)
    assert outcome.already_ran is False
    assert outcome.state.last_updated == "2026-07-24"


def test_same_day_rerun_is_a_no_op() -> None:
    first = run_dsl_cycle(fresh_state(), DOC, frame(), costs=COSTS)
    second = run_dsl_cycle(first.state, DOC, frame(), costs=COSTS)
    assert second.already_ran is True
    assert second.fills == ()
    assert second.state == first.state  # no double fill, no drift


def test_next_session_runs_again() -> None:
    first = run_dsl_cycle(fresh_state(), DOC, frame(), costs=COSTS)
    later = frame()
    later.index = pd.bdate_range(end="2026-07-27", periods=6)  # next trading day
    second = run_dsl_cycle(first.state, DOC, later, costs=COSTS)
    assert second.already_ran is False
    assert second.state.last_updated == "2026-07-27"
