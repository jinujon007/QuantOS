"""DSL evaluator tests (AT-002, ADR-049).

Semantics pinned here and in G-dsl-semantics-v1.md: kept-holdings-first
selection, alphabetical candidate fill, NaN warm-up = no signal,
stance mapping, cost-headroom sizing.
"""

import json

import pandas as pd

from algotrader.backend.domain.dsl import SINGLE_NAME_CAP, StrategyDoc
from algotrader.backend.domain.dsl_eval import DslContext, evaluate

BUY_RATE = 0.001191  # matches ZerodhaDeliveryCostModel's buy-side rate shape


def make_doc(**risk_overrides: object) -> StrategyDoc:
    risk: dict[str, object] = {
        "stop_loss_pct": 0.05,
        "target_pct": None,
        "position_sizing": {"method": "equal_weight", "max_positions": 10},
        "max_deployed_pct": 1.0,
    }
    risk.update(risk_overrides)
    return StrategyDoc.model_validate(
        {
            "dsl_version": "1.0",
            "name": "SMA trend",
            "universe": {"source": "pit_index", "index": "NIFTY50"},
            # Enter when close > SMA(3); exit when close < SMA(3).
            "entry": {
                "all": [
                    {
                        "left": {"price": True},
                        "op": ">",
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


def closes_frame(**series: list[float]) -> pd.DataFrame:
    length = len(next(iter(series.values())))
    index = pd.date_range("2026-01-01", periods=length, freq="D")
    return pd.DataFrame(series, index=index)


UP = [10.0, 10.0, 10.0, 13.0]  # close 13 > sma([10,10,13])=11 -> entry
DOWN = [13.0, 13.0, 13.0, 10.0]  # close 10 < sma -> exit / no entry
FLAT = [10.0, 10.0, 10.0, 10.0]  # close == sma -> neither (strict ops)


def ctx(frame: pd.DataFrame, holdings: dict[str, float] | None = None) -> DslContext:
    return DslContext(
        as_of=frame.index[-1],
        closes=frame,
        holdings=holdings or {},
        entry_prices={t: 1.0 for t in (holdings or {})},
    )


def test_entry_picks_signalling_tickers_only() -> None:
    frame = closes_frame(AAA=UP, BBB=DOWN, CCC=FLAT)
    target = evaluate(make_doc(), ctx(frame), buy_cost_rate=BUY_RATE)
    assert target.stance == "rebalance"
    assert set(target.weights) == {"AAA"}


def test_exit_drops_holding_and_stance_cash_when_nothing_left() -> None:
    frame = closes_frame(BBB=DOWN)
    target = evaluate(make_doc(), ctx(frame, holdings={"BBB": 5}), buy_cost_rate=BUY_RATE)
    assert target.stance == "cash"
    assert not target.weights


def test_kept_holding_survives_without_entry_signal() -> None:
    # FLAT: no entry signal, but also no exit signal -> holding kept.
    frame = closes_frame(CCC=FLAT)
    target = evaluate(make_doc(), ctx(frame, holdings={"CCC": 5}), buy_cost_rate=BUY_RATE)
    assert target.stance == "rebalance"
    assert set(target.weights) == {"CCC"}


def test_nothing_held_nothing_signalled_is_hold() -> None:
    frame = closes_frame(BBB=DOWN)
    target = evaluate(make_doc(), ctx(frame), buy_cost_rate=BUY_RATE)
    assert target.stance == "hold"


def test_max_positions_kept_first_then_alphabetical() -> None:
    frame = closes_frame(AAA=UP, BBB=UP, CCC=UP, DDD=FLAT)
    doc = make_doc(
        position_sizing={"method": "equal_weight", "max_positions": 2},
        max_deployed_pct=0.3,
    )
    # DDD is held (no exit signal) -> kept first; one slot remains for
    # the alphabetically-first entry candidate AAA.
    target = evaluate(doc, ctx(frame, holdings={"DDD": 5}), buy_cost_rate=BUY_RATE)
    assert set(target.weights) == {"DDD", "AAA"}


def test_warm_up_nan_produces_no_signal() -> None:
    frame = closes_frame(AAA=[12.0, 13.0])  # SMA(3) never warm
    target = evaluate(make_doc(), ctx(frame), buy_cost_rate=BUY_RATE)
    assert target.stance == "hold"


def test_sizing_cost_headroom() -> None:
    frame = closes_frame(AAA=UP, BBB=UP)
    doc = make_doc(
        position_sizing={"method": "equal_weight", "max_positions": 2},
        max_deployed_pct=0.3,
    )
    target = evaluate(doc, ctx(frame), buy_cost_rate=BUY_RATE)
    # weight per name = (0.3 / (1+rate)) / 2 — the debit incl. buy costs
    # then equals exactly the deployable capital (TD-017 lesson).
    expected = (0.3 / (1.0 + BUY_RATE)) / 2
    assert abs(target.weights["AAA"] - expected) < 1e-12
    assert sum(target.weights.values()) <= 1.0


def test_thin_candidate_set_never_breaches_the_single_name_cap() -> None:
    # max_deployed 1.0 over 10 slots passes the schema (10% per name), but
    # only one ticker signals. Splitting deployable capital across the
    # selected names would put ~100% into one stock — the ADR-048 cap is
    # platform policy, so the surplus stays in cash instead.
    frame = closes_frame(AAA=UP, BBB=DOWN, CCC=DOWN)
    target = evaluate(make_doc(), ctx(frame), buy_cost_rate=BUY_RATE)
    assert set(target.weights) == {"AAA"}
    assert target.weights["AAA"] <= SINGLE_NAME_CAP + 1e-9


def test_kept_holdings_also_respect_the_cap() -> None:
    frame = closes_frame(AAA=UP, CCC=FLAT)
    target = evaluate(make_doc(), ctx(frame, holdings={"CCC": 5}), buy_cost_rate=BUY_RATE)
    assert set(target.weights) == {"AAA", "CCC"}
    assert max(target.weights.values()) <= SINGLE_NAME_CAP + 1e-9


def test_deterministic_output() -> None:
    frame = closes_frame(AAA=UP, BBB=UP, CCC=FLAT)
    a = evaluate(make_doc(), ctx(frame, holdings={"CCC": 2}), buy_cost_rate=BUY_RATE)
    b = evaluate(make_doc(), ctx(frame, holdings={"CCC": 2}), buy_cost_rate=BUY_RATE)
    assert json.dumps(dict(a.weights), sort_keys=True) == json.dumps(dict(b.weights), sort_keys=True)
    assert a.stance == b.stance


def test_crossover_semantics_strict() -> None:
    # SMA(2) of AAA: [nan, 10.5, 12, 14]; closes: [10, 11, 13, 15].
    # close crossover SMA(2) needs prev_close <= prev_sma AND close > sma.
    # prev: 13 > 12 (already above) -> NOT a crossover on the last bar.
    doc_dict = make_doc().model_dump()
    doc_dict["entry"] = {
        "all": [
            {
                "left": {"price": True},
                "op": "crossover",
                "right": {"indicator": {"type": "SMA", "period": 2}},
            }
        ]
    }
    doc = StrategyDoc.model_validate(doc_dict)
    frame = closes_frame(AAA=[10.0, 11.0, 13.0, 15.0])
    target = evaluate(doc, ctx(frame), buy_cost_rate=BUY_RATE)
    assert target.stance == "hold"  # above throughout — never crossed today
    # Now a genuine cross on the final bar: prev 9 <= 9.5, now 12 > 10.5
    frame2 = closes_frame(AAA=[10.0, 9.0, 12.0])
    target2 = evaluate(doc, ctx(frame2), buy_cost_rate=BUY_RATE)
    assert target2.stance == "rebalance"
    assert set(target2.weights) == {"AAA"}
