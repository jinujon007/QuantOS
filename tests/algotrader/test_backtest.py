"""Backtest engine tests (AT-003).

Hand-traced scenario pins the composed semantics: T+1 fills via
quantos_core accounting, stop-loss/target exits, DSL evaluation days,
deterministic replay.
"""

import json

import pandas as pd
import pytest

from algotrader.backend.domain.backtest import Trade, _metrics, run_backtest
from algotrader.backend.domain.dsl import StrategyDoc
from quantos_core.portfolio.costs import ZerodhaDeliveryCostModel


def doc_with(entry_op: str = ">", **risk_overrides: object) -> StrategyDoc:
    risk: dict[str, object] = {
        "stop_loss_pct": 0.10,
        "target_pct": None,
        "position_sizing": {"method": "equal_weight", "max_positions": 10},
        "max_deployed_pct": 1.0,
    }
    risk.update(risk_overrides)
    return StrategyDoc.model_validate(
        {
            "dsl_version": "1.0",
            "name": "close vs sma3",
            "universe": {"source": "pit_index", "index": "NIFTY50"},
            "entry": {
                "all": [
                    {
                        "left": {"price": True},
                        "op": entry_op,
                        "right": {"indicator": {"type": "SMA", "period": 3}},
                    }
                ]
            },
            "exit": {
                "any": [
                    {
                        "left": {"price": True},
                        "op": "<",
                        "right": {"indicator": {"type": "SMA", "period": 3}},
                    }
                ]
            },
            "risk": risk,
            "schedule": {"frequency": "daily", "days": ["MON", "TUE", "WED", "THU", "FRI"]},
        }
    )


COSTS = ZerodhaDeliveryCostModel()


def frame(**series: list[float]) -> pd.DataFrame:
    length = len(next(iter(series.values())))
    index = pd.bdate_range("2026-01-05", periods=length)  # Mon onward, weekdays
    return pd.DataFrame(series, index=index)


def test_signal_fills_next_session() -> None:
    # AAA: flat 10,10,10 then 13 (entry signal on day 4), fill on day 5.
    closes = frame(AAA=[10.0, 10.0, 10.0, 13.0, 13.5, 13.5])
    result = run_backtest(doc_with(), closes, initial_capital=100_000.0, costs=COSTS)
    buys = [t for t in result.trades if t.side == "BUY"]
    assert len(buys) == 1
    assert buys[0].date == "2026-01-09"  # T+1 after the signal day
    assert buys[0].price == pytest.approx(13.5)


def test_stop_loss_exits() -> None:
    # Entry signal day 4 (13 > sma), buy fills day 5 at 13.5, then crash
    # to 11.0 on day 6 (< 13.5*0.9 = 12.15) -> stop queued day 6, sells day 7.
    closes = frame(AAA=[10.0, 10.0, 10.0, 13.0, 13.5, 11.0, 11.2])
    result = run_backtest(doc_with(), closes, initial_capital=100_000.0, costs=COSTS)
    sells = [t for t in result.trades if t.side == "SELL"]
    assert len(sells) == 1
    assert sells[0].reason == "stop_loss"
    assert sells[0].date == "2026-01-13"


def test_target_exit() -> None:
    # Buy at 13.5 (day 5); target 10% -> 14.85; day 6 close 15.0 >= 14.85
    # queues target exit; sells day 7. Exit rule (close < sma3) does NOT
    # fire first because closes keep rising.
    closes = frame(AAA=[10.0, 10.0, 10.0, 13.0, 13.5, 15.0, 15.1])
    result = run_backtest(doc_with(target_pct=0.10), closes, initial_capital=100_000.0, costs=COSTS)
    sells = [t for t in result.trades if t.side == "SELL"]
    assert len(sells) == 1
    assert sells[0].reason == "target"
    assert sells[0].date == "2026-01-13"


def test_equity_curve_shape_and_metrics() -> None:
    closes = frame(AAA=[10.0, 10.0, 10.0, 13.0, 13.5, 13.5, 14.0, 14.5])
    result = run_backtest(doc_with(), closes, initial_capital=100_000.0, costs=COSTS)
    assert len(result.equity_curve) == len(closes.index)
    assert result.equity_curve[0][1] == pytest.approx(100_000.0)
    assert set(result.metrics) == {
        "total_return_pct",
        "cagr_pct",
        "sharpe",
        "max_drawdown_pct",
        "win_rate_pct",
        "num_trades",
        "final_value",
    }
    # Never traded above initial on day one; final value reflects the book.
    assert result.metrics["final_value"] == pytest.approx(result.equity_curve[-1][1])


def test_metrics_are_hand_computed() -> None:
    # These are the headline numbers on the results page, so pin the actual
    # arithmetic rather than the key set: a sign flip in drawdown, ddof=0 in
    # Sharpe, or a wrong CAGR exponent would otherwise ship silently.
    equity = [("2026-01-01", 100.0), ("2026-01-02", 110.0), ("2026-01-05", 99.0)]
    metrics = _metrics(equity, [], COSTS)

    assert metrics["total_return_pct"] == pytest.approx(-1.0)  # 99/100 - 1
    assert metrics["final_value"] == pytest.approx(99.0)
    # Daily returns: +10%, -10%. Peak 110 -> trough 99 is -10%.
    assert metrics["max_drawdown_pct"] == pytest.approx(-10.0)
    daily = pd.Series([0.10, -0.10])
    expected_sharpe = float(daily.mean() / daily.std(ddof=1) * (252.0**0.5))
    assert metrics["sharpe"] == pytest.approx(round(expected_sharpe, 4))
    # 3 sessions of a 252-day year: (99/100)^(252/3) - 1.
    assert metrics["cagr_pct"] == pytest.approx(round(100.0 * ((0.99 ** (252.0 / 3.0)) - 1.0), 4))
    assert metrics["win_rate_pct"] == pytest.approx(0.0)  # no round trips
    assert metrics["num_trades"] == pytest.approx(0.0)


def test_win_rate_counts_costs_not_just_price() -> None:
    # A sell above the buy price still loses money once both sides' costs
    # are paid — the win test must be net, not gross.
    equity = [("2026-01-01", 100.0), ("2026-01-02", 100.0)]
    barely_up = [
        Trade(date="2026-01-01", side="BUY", ticker="AAA", shares=1.0, price=100.0, reason="rebalance_entry"),
        Trade(date="2026-01-02", side="SELL", ticker="AAA", shares=1.0, price=100.05, reason="rebalance_exit"),
    ]
    assert _metrics(equity, barely_up, COSTS)["win_rate_pct"] == pytest.approx(0.0)

    clearly_up = [
        barely_up[0],
        Trade(date="2026-01-02", side="SELL", ticker="AAA", shares=1.0, price=120.0, reason="target"),
    ]
    assert _metrics(equity, clearly_up, COSTS)["win_rate_pct"] == pytest.approx(100.0)

    # A SELL with no matching BUY is not a round trip and must not count.
    orphan = [clearly_up[1]]
    assert _metrics(equity, orphan, COSTS)["win_rate_pct"] == pytest.approx(0.0)


def test_no_signal_never_trades_and_flat_equity() -> None:
    closes = frame(AAA=[10.0] * 6)
    result = run_backtest(doc_with(), closes, initial_capital=50_000.0, costs=COSTS)
    assert result.trades == ()
    assert all(v == pytest.approx(50_000.0) for _, v in result.equity_curve)
    assert result.metrics["max_drawdown_pct"] == pytest.approx(0.0)


def test_deterministic_replay_byte_identical() -> None:
    closes = frame(
        AAA=[10.0, 10.0, 10.0, 13.0, 13.5, 11.0, 11.2, 12.0],
        BBB=[20.0, 20.0, 20.0, 26.0, 27.0, 27.5, 28.0, 28.5],
    )

    def serialize() -> str:
        result = run_backtest(doc_with(), closes, initial_capital=100_000.0, costs=COSTS)
        return json.dumps(
            {
                "equity": result.equity_curve,
                "trades": [t.__dict__ for t in result.trades],
                "metrics": result.metrics,
            },
            sort_keys=True,
        )

    assert serialize() == serialize()


def test_weekly_schedule_evaluates_once_per_week() -> None:
    # Weekly on FRI only: signals on other days never queue entries.
    doc_dict = doc_with().model_dump()
    doc_dict["schedule"] = {"frequency": "weekly", "days": ["FRI"]}
    doc = StrategyDoc.model_validate(doc_dict)
    # 10 business days; entry condition true from day 4 onward.
    closes = frame(AAA=[10.0, 10.0, 10.0, 13.0, 13.5, 14.0, 14.2, 14.4, 14.6, 14.8])
    result = run_backtest(doc, closes, initial_capital=100_000.0, costs=COSTS)
    buys = [t for t in result.trades if t.side == "BUY"]
    # First Friday in range is 2026-01-09 (signal true) -> fill Monday 12th.
    assert len(buys) == 1
    assert buys[0].date == "2026-01-12"
