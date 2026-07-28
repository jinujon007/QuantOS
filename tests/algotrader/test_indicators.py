"""Pinned indicator tests (AT-002, ADR-049/ADR-043 discipline).

Every expected value is hand-computed in a comment at the assertion —
the test pins the formula, not the library's current behavior.
Warm-up rule: an indicator is NaN until its period is satisfied, and a
NaN never produces a signal (fail-closed).
"""

import numpy as np
import pandas as pd
import pytest

from algotrader.backend.domain import indicators as ind

CLOSES = pd.Series(
    [10.0, 11.0, 12.0, 11.0, 10.0, 9.0, 10.0, 11.0],
    index=pd.date_range("2026-01-01", periods=8, freq="D"),
)


def test_sma() -> None:
    out = ind.sma(CLOSES, period=3)
    assert np.isnan(out.iloc[0]) and np.isnan(out.iloc[1])
    # (10+11+12)/3 = 11.0 ; (11+12+11)/3 = 34/3 ; (12+11+10)/3 = 11.0
    assert out.iloc[2] == pytest.approx(11.0)
    assert out.iloc[3] == pytest.approx(34 / 3)
    assert out.iloc[4] == pytest.approx(11.0)


def test_ema() -> None:
    out = ind.ema(CLOSES, period=3)
    # alpha = 2/(3+1) = 0.5, seeded with first close (adjust=False):
    # e0=10; e1=0.5*11+0.5*10=10.5; e2=0.5*12+0.5*10.5=11.25;
    # e3=0.5*11+0.5*11.25=11.125
    # Warm-up rule: NaN until `period` observations exist (indices 0-1).
    assert np.isnan(out.iloc[1])
    assert out.iloc[2] == pytest.approx(11.25)
    assert out.iloc[3] == pytest.approx(11.125)


def test_rsi_wilder() -> None:
    out = ind.rsi(CLOSES, period=3)
    # Deltas: +1,+1,-1,-1,-1,+1,+1
    # Wilder smoothing, alpha=1/3, seeded at first delta (adjust=False):
    # gains:  1, 1, 0, 0, 0, 1, 1 ; losses: 0, 0, 1, 1, 1, 0, 0
    # avg_gain: g1=1; g2=(2/3)+(1/3)=1; g3=2/3; g4=4/9; g5=8/27;
    #           g6=(2/3)(8/27)+1/3=43/81; g7=(2/3)(43/81)+1/3=167/243
    # avg_loss: l1=0; l2=0; l3=1/3; l4=5/9; l5=19/27; l6=38/81; l7=76/243
    # index 7: RS=167/76, RSI = 100·167/(167+76) = 100·167/243 = 68.7243...
    assert np.isnan(out.iloc[2])  # only 2 deltas seen — not warm
    assert out.iloc[7] == pytest.approx(100 * 167 / 243, rel=1e-9)


def test_rsi_all_gains_is_100() -> None:
    rising = pd.Series(
        [1.0, 2.0, 3.0, 4.0, 5.0, 6.0],
        index=pd.date_range("2026-01-01", periods=6, freq="D"),
    )
    out = ind.rsi(rising, period=3)
    # avg_loss = 0 everywhere -> RSI pinned to 100 by definition.
    assert out.iloc[5] == pytest.approx(100.0)


def test_rsi_all_losses_is_0() -> None:
    falling = pd.Series(
        [6.0, 5.0, 4.0, 3.0, 2.0, 1.0],
        index=pd.date_range("2026-01-01", periods=6, freq="D"),
    )
    out = ind.rsi(falling, period=3)
    assert out.iloc[5] == pytest.approx(0.0)


def test_rsi_flat_series_is_nan_not_100() -> None:
    # An unchanged close has avg_gain = avg_loss = 0. Reading that as 100
    # (Wilder's all-gain convention) makes a dead illiquid ticker look
    # maximally overbought: "RSI > 70" exits fire and "RSI < 30" entries
    # become impossible on a stock that never moved. No movement is no
    # signal — NaN, per this module's fail-closed warm-up contract.
    flat = pd.Series([10.0] * 6, index=pd.date_range("2026-01-01", periods=6, freq="D"))
    out = ind.rsi(flat, period=3)
    assert out.iloc[3:].isna().all()


def test_macd_components() -> None:
    closes = pd.Series(np.linspace(10, 20, 40), index=pd.date_range("2026-01-01", periods=40, freq="D"))
    line = ind.macd_line(closes, fast=3, slow=6)
    signal = ind.macd_signal(closes, fast=3, slow=6, signal=4)
    hist = ind.macd_histogram(closes, fast=3, slow=6, signal=4)
    # Definition pins: line = EMA(fast) - EMA(slow); hist = line - signal.
    warm = ~(line.isna() | signal.isna())
    assert warm.any()
    pd.testing.assert_series_equal(hist[warm], (line - signal)[warm], check_names=False)
    # On a linear uptrend the fast EMA leads: line > 0 once warm.
    assert (line[warm] > 0).all()


def test_bollinger_bands() -> None:
    upper = ind.bollinger(CLOSES, period=3, std_mult=2.0, component="upper")
    middle = ind.bollinger(CLOSES, period=3, std_mult=2.0, component="middle")
    lower = ind.bollinger(CLOSES, period=3, std_mult=2.0, component="lower")
    # index 2: mean=11, population std (ddof=0) of [10,11,12] = sqrt(2/3)
    sd = float(np.sqrt(2 / 3))
    assert middle.iloc[2] == pytest.approx(11.0)
    assert upper.iloc[2] == pytest.approx(11.0 + 2 * sd)
    assert lower.iloc[2] == pytest.approx(11.0 - 2 * sd)


def test_donchian_prior_bar_window() -> None:
    upper = ind.donchian(CLOSES, period=3, component="upper")
    lower = ind.donchian(CLOSES, period=3, component="lower")
    # Window is the PRIOR `period` bars (shift(1)) so a breakout test
    # `close > upper` never compares a bar against itself.
    # index 3: prior 3 closes [10,11,12] -> upper 12, lower 10
    assert upper.iloc[3] == pytest.approx(12.0)
    assert lower.iloc[3] == pytest.approx(10.0)
    # index 6: prior 3 closes [11,10,9] -> upper 11, lower 9
    assert upper.iloc[6] == pytest.approx(11.0)
    assert lower.iloc[6] == pytest.approx(9.0)
    assert np.isnan(upper.iloc[2])  # only 2 prior bars — not warm


def test_indicators_never_mutate_input() -> None:
    frozen = CLOSES.copy()
    ind.sma(CLOSES, period=3)
    ind.rsi(CLOSES, period=3)
    ind.donchian(CLOSES, period=3, component="upper")
    pd.testing.assert_series_equal(CLOSES, frozen)
