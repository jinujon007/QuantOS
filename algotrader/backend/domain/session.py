"""One EOD session step, shared by the backtest engine and the paper
dsl_cycle (AT-006). Pure: state in, state out, fills reported.

Order is load-bearing (mirrors quantos_core's paper cycle): fill the
T+1 queue first (yesterday's decisions at today's close), then protective
exits (stop-loss, target), then — on evaluation days only — the DSL
decision. A same-day decision never fills same-day.
"""

from dataclasses import dataclass

import pandas as pd

from algotrader.backend.domain.dsl import StrategyDoc
from algotrader.backend.domain.dsl_eval import DslContext, evaluate
from quantos_core.portfolio.accounting import (
    Fill,
    fill_pending,
    queue_cash_exit,
    queue_rebalance,
    queue_stop_losses,
    total_value,
)
from quantos_core.portfolio.costs import CostModel
from quantos_core.portfolio.state import PendingOrder, PortfolioState


@dataclass(frozen=True)
class SessionOutcome:
    state: PortfolioState
    fills: tuple[Fill, ...]
    value: float


def queue_target_exits(
    state: PortfolioState, prices: dict[str, float], target_pct: float, today: str
) -> PortfolioState:
    """Queue an exit for every position at or above its profit target.

    Algotrader-owned pure transition (ADR-048): mirrors quantos_core's
    stop-loss queueing invariants — sorted for determinism, never
    double-queues, missing price queues nothing.
    """
    queued = state.queued_tickers()
    pending = list(state.pending)
    for ticker in sorted(state.positions):
        if ticker in queued:
            continue
        price = prices.get(ticker)
        position = state.positions[ticker]
        if price is not None and price >= position.entry_price * (1 + target_pct):
            pending.append(
                PendingOrder(
                    side="SELL",
                    ticker=ticker,
                    shares=position.shares,
                    reason="target",
                    queued_on=today,
                )
            )
    return state.model_copy(update={"pending": pending})


def apply_session(
    state: PortfolioState,
    doc: StrategyDoc,
    closes: pd.DataFrame,
    ts: pd.Timestamp,
    *,
    costs: CostModel,
    evaluation_day: bool,
) -> SessionOutcome:
    today = ts.strftime("%Y-%m-%d")
    row = closes.loc[ts].dropna()
    prices = {str(t): float(p) for t, p in row.items() if p > 0}

    outcome = fill_pending(state, prices, today, costs)
    state = outcome.state

    state = queue_stop_losses(state, prices, doc.risk.stop_loss_pct, today).state
    if doc.risk.target_pct is not None:
        state = queue_target_exits(state, prices, doc.risk.target_pct, today)

    if evaluation_day:
        ctx = DslContext(
            as_of=ts,
            closes=closes.loc[:ts],
            holdings={t: p.shares for t, p in state.positions.items()},
            entry_prices={t: p.entry_price for t, p in state.positions.items()},
        )
        target = evaluate(doc, ctx, buy_cost_rate=costs.buy_rate)
        if target.stance == "rebalance":
            state = queue_rebalance(state, target, total_value(state, prices), today).state
        elif target.stance == "cash":
            state = queue_cash_exit(state, today).state
        # 'hold': nothing to do.

    return SessionOutcome(state=state, fills=outcome.fills, value=total_value(state, prices))
