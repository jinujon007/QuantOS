"""Deterministic EOD backtest engine (AT-003, ADR-046 §3).

A NEW engine, not a fork: composes quantos_core parts — ADR-037
accounting pure transitions, the single CostModel port — with the
AT-002 DSL evaluator. The frozen momentum_backtest.py stays untouched
(ADR-021). One new pure transition lives here: the target-profit exit
(no composed part implements ``target_pct``).

Per-session order of operations (mirrors the paper cycle's load-bearing
ordering): fill T+1 queue → stop-losses → target exits → scheduled DSL
evaluation → mark equity. Same DSL + same frame ⇒ byte-identical output.
"""

from dataclasses import dataclass

import pandas as pd

from algotrader.backend.domain.dsl import StrategyDoc
from algotrader.backend.domain.dsl_eval import DslContext, evaluate
from quantos_core.portfolio.accounting import (
    fill_pending,
    queue_cash_exit,
    queue_rebalance,
    queue_stop_losses,
    total_value,
)
from quantos_core.portfolio.costs import CostModel
from quantos_core.portfolio.state import PendingOrder, PortfolioState

_WEEKDAY_CODES = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")


@dataclass(frozen=True)
class Trade:
    date: str
    side: str
    ticker: str
    shares: float
    price: float
    reason: str


@dataclass(frozen=True)
class BacktestResult:
    equity_curve: tuple[tuple[str, float], ...]  # (ISO date, total value)
    trades: tuple[Trade, ...]
    metrics: dict[str, float]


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


def _evaluation_dates(index: pd.DatetimeIndex, doc: StrategyDoc) -> set[pd.Timestamp]:
    """G-dsl-semantics §4: daily = every listed trading day; weekly = the
    last listed day of each ISO week that is a trading day."""
    listed = {ts for ts in index if _WEEKDAY_CODES[ts.weekday()] in doc.schedule.days}
    if doc.schedule.frequency == "daily":
        return listed
    by_week: dict[tuple[int, int], pd.Timestamp] = {}
    for ts in sorted(listed):
        iso = ts.isocalendar()
        by_week[(iso.year, iso.week)] = ts  # last listed day wins
    return set(by_week.values())


def _metrics(equity: list[tuple[str, float]], trades: list[Trade], costs: CostModel) -> dict[str, float]:
    values = pd.Series([v for _, v in equity])
    start, end = values.iloc[0], values.iloc[-1]
    total_return = end / start - 1.0
    sessions = len(values)
    years = sessions / 252.0
    # CAGR = (end/start)^(1/years) - 1 (annualized geometric growth).
    cagr = (end / start) ** (1.0 / years) - 1.0 if years > 0 and start > 0 else 0.0
    daily = values.pct_change().dropna()
    # Sharpe = mean(daily) / std(daily, ddof=1) * sqrt(252), rf = 0
    # (ADR-043 convention, matching tools/paper_metrics.py).
    sharpe = 0.0
    if len(daily) >= 2 and float(daily.std(ddof=1)) > 0:
        sharpe = float(daily.mean() / daily.std(ddof=1) * (252.0**0.5))
    # Max drawdown = min(equity / running peak - 1).
    drawdown = float((values / values.cummax() - 1.0).min())

    # Win = net sell proceeds beat gross cost basis per share:
    # sell_price*(1-sell_rate) > entry_price*(1+buy_rate). Entry price is
    # recovered from the matching BUY fill (single position per ticker).
    entry_by_ticker: dict[str, float] = {}
    wins = 0
    round_trips = 0
    for trade in trades:
        if trade.side == "BUY":
            entry_by_ticker[trade.ticker] = trade.price
        else:
            entry = entry_by_ticker.pop(trade.ticker, None)
            if entry is None:
                continue
            round_trips += 1
            if trade.price * (1 - costs.sell_rate) > entry * (1 + costs.buy_rate):
                wins += 1
    win_rate = 100.0 * wins / round_trips if round_trips else 0.0

    return {
        "total_return_pct": round(100.0 * total_return, 4),
        "cagr_pct": round(100.0 * cagr, 4),
        "sharpe": round(sharpe, 4),
        "max_drawdown_pct": round(100.0 * drawdown, 4),
        "win_rate_pct": round(win_rate, 2),
        "num_trades": float(len(trades)),
        "final_value": round(float(end), 2),
    }


def run_backtest(
    doc: StrategyDoc,
    closes: pd.DataFrame,
    *,
    initial_capital: float,
    costs: CostModel,
) -> BacktestResult:
    state = PortfolioState(
        id="backtest",
        cash=initial_capital,
        positions={},
        pending=[],
        start_date=closes.index[0].strftime("%Y-%m-%d"),
        last_updated="",
        last_rebalance_date="",
    )
    evaluation_dates = _evaluation_dates(closes.index, doc)
    equity: list[tuple[str, float]] = []
    trades: list[Trade] = []

    for ts in closes.index:
        today = ts.strftime("%Y-%m-%d")
        row = closes.loc[ts].dropna()
        prices = {str(t): float(p) for t, p in row.items() if p > 0}

        outcome = fill_pending(state, prices, today, costs)
        state = outcome.state
        trades.extend(
            Trade(
                date=today,
                side=fill.side,
                ticker=fill.ticker,
                shares=round(fill.shares, 6),
                price=fill.price,
                reason=fill.reason,
            )
            for fill in outcome.fills
        )

        state = queue_stop_losses(state, prices, doc.risk.stop_loss_pct, today).state
        if doc.risk.target_pct is not None:
            state = queue_target_exits(state, prices, doc.risk.target_pct, today)

        if ts in evaluation_dates:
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

        equity.append((today, round(total_value(state, prices), 2)))

    return BacktestResult(
        equity_curve=tuple(equity),
        trades=tuple(trades),
        metrics=_metrics(equity, trades, costs),
    )
