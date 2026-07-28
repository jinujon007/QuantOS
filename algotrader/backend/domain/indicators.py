"""DSL v1 indicators — pure functions over adjusted close series (ADR-049).

Contract shared by all: input is a date-indexed close Series; output is
a Series on the same index that is NaN until the indicator is warm
(period satisfied). NaN never produces a signal downstream — the
evaluator treats it as condition-False (fail-closed).

Exact semantics live in docs/algotrader_venture/G-dsl-semantics-v1.md
and are pinned by hand-computed tests (ADR-043 discipline).
"""

from typing import Literal

import numpy as np
import pandas as pd

BollingerComponent = Literal["upper", "middle", "lower"]
DonchianComponent = Literal["upper", "lower"]


def _warm_mask(closes: pd.Series, period: int) -> pd.Series:
    """False for the first period-1 observations."""
    counted = pd.Series(np.arange(1, len(closes) + 1), index=closes.index)
    return counted >= period


def sma(closes: pd.Series, period: int) -> pd.Series:
    return closes.rolling(window=period, min_periods=period).mean()


def ema(closes: pd.Series, period: int) -> pd.Series:
    # alpha = 2/(period+1), seeded with the first close (adjust=False).
    out = closes.ewm(span=period, adjust=False).mean()
    return out.where(_warm_mask(closes, period))


def rsi(closes: pd.Series, period: int) -> pd.Series:
    # Wilder smoothing: alpha = 1/period over gains/losses, seeded at the
    # first delta. All-gain windows pin RSI to 100 (avg_loss = 0); a window
    # with no movement at all is NaN, not 100 — zero gains and zero losses
    # carry no signal, and calling it "overbought" would fire exit rules on
    # a flatlining illiquid ticker.
    delta = closes.diff()
    gains = delta.clip(lower=0.0)
    losses = (-delta).clip(lower=0.0)
    avg_gain = gains.iloc[1:].ewm(alpha=1.0 / period, adjust=False).mean()
    avg_loss = losses.iloc[1:].ewm(alpha=1.0 / period, adjust=False).mean()
    out = pd.Series(np.nan, index=closes.index)
    computed = 100.0 - 100.0 / (1.0 + avg_gain / avg_loss)
    computed = computed.where(avg_loss > 0, np.where(avg_gain > 0, 100.0, np.nan))
    out.loc[avg_gain.index] = computed
    # Warm after `period` deltas = period+1 closes.
    return out.where(_warm_mask(closes, period + 1))


def macd_line(closes: pd.Series, fast: int, slow: int) -> pd.Series:
    return ema(closes, fast) - ema(closes, slow)


def macd_signal(closes: pd.Series, fast: int, slow: int, signal: int) -> pd.Series:
    line = macd_line(closes, fast, slow).dropna()
    out = pd.Series(np.nan, index=closes.index)
    if len(line) >= signal:
        smoothed = line.ewm(span=signal, adjust=False).mean()
        counted = pd.Series(np.arange(1, len(smoothed) + 1), index=smoothed.index)
        out.loc[smoothed.index] = smoothed.where(counted >= signal)
    return out


def macd_histogram(closes: pd.Series, fast: int, slow: int, signal: int) -> pd.Series:
    return macd_line(closes, fast, slow) - macd_signal(closes, fast, slow, signal)


def bollinger(closes: pd.Series, period: int, std_mult: float, component: BollingerComponent) -> pd.Series:
    middle = closes.rolling(window=period, min_periods=period).mean()
    if component == "middle":
        return middle
    # Population std (ddof=0): the band measures dispersion of the
    # window itself, not a sample estimate.
    sd = closes.rolling(window=period, min_periods=period).std(ddof=0)
    return middle + std_mult * sd if component == "upper" else middle - std_mult * sd


def donchian(closes: pd.Series, period: int, component: DonchianComponent) -> pd.Series:
    # Prior-bar window (shift(1)): "close > upper" is a true breakout of
    # the previous `period` bars, never a self-comparison.
    shifted = closes.shift(1)
    if component == "upper":
        return shifted.rolling(window=period, min_periods=period).max()
    return shifted.rolling(window=period, min_periods=period).min()
