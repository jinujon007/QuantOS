"""DSL v1 evaluator — pure, deterministic, holdings-aware (AT-002, ADR-049).

Consumes an algotrader-owned ``DslContext`` (quantos_core's
StrategyContext carries closes only — exit rules need holdings) and
emits a quantos_core ``TargetWeights``, reusing its validation verbatim.

Per-ticker semantics (pinned in G-dsl-semantics-v1.md):
- warm-up: any NaN operand value ⇒ the condition is False (fail-closed);
- crossover: prev_left <= prev_right AND left > right on the as_of bar;
- selection: holdings whose exit group is NOT satisfied are kept first,
  then entry candidates in alphabetical ticker order fill remaining
  ``max_positions`` slots;
- sizing: equal weight of ``max_deployed_pct / (1 + buy_cost_rate)``
  so the debit including buy costs never exceeds deployable capital
  (the TD-017 lesson);
- stance: kept∪entered nonempty ⇒ 'rebalance'; empty but positions were
  held ⇒ 'cash' (liquidate); empty and nothing held ⇒ 'hold'.
"""

import math
from dataclasses import dataclass
from typing import Mapping

import pandas as pd

from algotrader.backend.domain import indicators as ind
from algotrader.backend.domain.dsl import (
    SINGLE_NAME_CAP,
    Condition,
    ConditionGroup,
    ConstOperand,
    IndicatorSpec,
    Operand,
    PriceOperand,
    StrategyDoc,
)
from quantos_core.strategies.base import TargetWeights


@dataclass(frozen=True)
class DslContext:
    """Everything the evaluator may look at — supplied by the caller."""

    as_of: pd.Timestamp
    closes: pd.DataFrame  # date-indexed adjusted closes, one column per ticker
    holdings: Mapping[str, float]
    entry_prices: Mapping[str, float]


def _indicator_series(spec: IndicatorSpec, closes: pd.Series) -> pd.Series:
    if spec.type == "SMA":
        return ind.sma(closes, spec.period)
    if spec.type == "EMA":
        return ind.ema(closes, spec.period)
    if spec.type == "RSI":
        return ind.rsi(closes, spec.period)
    if spec.type == "MACD":
        fast = spec.fast if spec.fast is not None else 12
        slow = spec.slow if spec.slow is not None else 26
        signal = spec.signal_period if spec.signal_period is not None else 9
        if spec.component == "line":
            return ind.macd_line(closes, fast, slow)
        if spec.component == "signal":
            return ind.macd_signal(closes, fast, slow, signal)
        return ind.macd_histogram(closes, fast, slow, signal)
    if spec.type == "BOLLINGER":
        mult = spec.std_mult if spec.std_mult is not None else 2.0
        assert spec.component in ("upper", "middle", "lower")
        return ind.bollinger(closes, spec.period, mult, spec.component)
    assert spec.type == "DONCHIAN"
    assert spec.component in ("upper", "lower")
    return ind.donchian(closes, spec.period, spec.component)


def _values(operand: Operand, closes: pd.Series, as_of: pd.Timestamp) -> tuple[float, float]:
    """(previous, current) operand values at the as_of bar."""
    if isinstance(operand, ConstOperand):
        return operand.value, operand.value
    series = closes if isinstance(operand, PriceOperand) else _indicator_series(operand.indicator, closes)
    window = series.loc[:as_of]
    if len(window) < 2:
        return math.nan, math.nan
    return float(window.iloc[-2]), float(window.iloc[-1])


def _condition_true(condition: Condition, closes: pd.Series, as_of: pd.Timestamp) -> bool:
    prev_left, left = _values(condition.left, closes, as_of)
    prev_right, right = _values(condition.right, closes, as_of)
    if any(math.isnan(v) for v in (left, right)):
        return False  # warm-up / missing data: no signal (fail-closed)
    if condition.op == "crossover":
        if math.isnan(prev_left) or math.isnan(prev_right):
            return False
        return prev_left <= prev_right and left > right
    if condition.op == "crossunder":
        if math.isnan(prev_left) or math.isnan(prev_right):
            return False
        return prev_left >= prev_right and left < right
    if condition.op == ">":
        return left > right
    if condition.op == "<":
        return left < right
    if condition.op == ">=":
        return left >= right
    return left <= right


def _group_true(group: ConditionGroup, closes: pd.Series, as_of: pd.Timestamp) -> bool:
    results = (_condition_true(c, closes, as_of) for c in group.conditions)
    return all(results) if group.mode == "all" else any(results)


def evaluate(doc: StrategyDoc, ctx: DslContext, *, buy_cost_rate: float) -> TargetWeights:
    tickers = sorted(ctx.closes.columns)

    kept = [
        ticker
        for ticker in sorted(ctx.holdings)
        if ticker in ctx.closes.columns and not _group_true(doc.exit, ctx.closes[ticker], ctx.as_of)
    ]

    max_positions = doc.risk.position_sizing.max_positions
    slots = max_positions - len(kept)
    entries: list[str] = []
    if slots > 0:
        for ticker in tickers:
            if ticker in ctx.holdings:
                continue
            if _group_true(doc.entry, ctx.closes[ticker], ctx.as_of):
                entries.append(ticker)
                if len(entries) == slots:
                    break

    selected = kept + entries
    if not selected:
        return TargetWeights(stance="cash" if ctx.holdings else "hold")

    deployable = doc.risk.max_deployed_pct / (1.0 + buy_cost_rate)
    # The schema only proves deployable/max_positions ≤ the cap. With fewer
    # candidates than slots, splitting across them alone would concentrate
    # far past it (one candidate ⇒ ~100% in one name), so clamp per name and
    # leave the unallocated remainder in cash (ADR-048 is platform policy).
    weight = min(deployable / len(selected), SINGLE_NAME_CAP)
    return TargetWeights(stance="rebalance", weights={t: weight for t in selected})
