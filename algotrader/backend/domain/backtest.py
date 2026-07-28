"""Deterministic EOD backtest engine (AT-003, ADR-046 §3).

A NEW engine, not a fork: composes quantos_core parts — ADR-037
accounting pure transitions, the single CostModel port — with the
AT-002 DSL evaluator, via the shared per-session step in session.py
(also used by the AT-006 paper dsl_cycle). The frozen
momentum_backtest.py stays untouched (ADR-021).

Same DSL + same frame ⇒ byte-identical output.
"""

from dataclasses import dataclass

import pandas as pd

from algotrader.backend.domain.dsl import StrategyDoc
from algotrader.backend.domain.schedule import evaluation_dates
from algotrader.backend.domain.session import apply_session
from quantos_core.portfolio.costs import CostModel
from quantos_core.portfolio.state import PortfolioState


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
    eval_days = evaluation_dates(closes.index, doc)
    equity: list[tuple[str, float]] = []
    trades: list[Trade] = []

    for ts in closes.index:
        today = ts.strftime("%Y-%m-%d")
        outcome = apply_session(state, doc, closes, ts, costs=costs, evaluation_day=ts in eval_days)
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
        equity.append((today, round(outcome.value, 2)))

    return BacktestResult(
        equity_curve=tuple(equity),
        trades=tuple(trades),
        metrics=_metrics(equity, trades, costs),
    )
