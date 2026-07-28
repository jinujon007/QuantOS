"""DSL schedule semantics (G-dsl-semantics §4), shared by backtest and
paper cycle.

The rule must be CAUSAL: whether a session is an evaluation day can
depend only on the exchange calendar, never on how much of the future
happens to be in the price frame. A frame-relative rule made "weekly"
mean "every day" in paper trading, where the frame always ends today.
"""

import pandas as pd

from algotrader.backend.domain.dsl import StrategyDoc
from algotrader.backend.domain.schedule import evaluation_dates

ALL_DAYS = ["MON", "TUE", "WED", "THU", "FRI"]


def doc_with(frequency: str, days: list[str] | None = None) -> StrategyDoc:
    return StrategyDoc.model_validate(
        {
            "dsl_version": "1.0",
            "name": "schedule probe",
            "universe": {"source": "pit_index", "index": "NIFTY500"},
            "entry": {"all": [{"left": {"price": True}, "op": ">", "right": {"value": 1}}]},
            "exit": {"any": [{"left": {"price": True}, "op": "<", "right": {"value": 1}}]},
            "risk": {
                "stop_loss_pct": 0.05,
                "target_pct": None,
                "position_sizing": {"method": "equal_weight", "max_positions": 10},
                "max_deployed_pct": 1.0,
            },
            "schedule": {"frequency": frequency, "days": days or ALL_DAYS},
        }
    )


def index_of(*days: str) -> pd.DatetimeIndex:
    return pd.DatetimeIndex([pd.Timestamp(d) for d in days])


def test_daily_evaluates_every_listed_day() -> None:
    # 2026-01-05..09 is a full Mon-Fri trading week.
    frame = index_of("2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09")
    assert evaluation_dates(frame, doc_with("daily")) == set(frame)


def test_daily_skips_unlisted_weekdays() -> None:
    frame = index_of("2026-01-05", "2026-01-06", "2026-01-07")
    dates = evaluation_dates(frame, doc_with("daily", ["MON", "WED"]))
    assert dates == {pd.Timestamp("2026-01-05"), pd.Timestamp("2026-01-07")}


def test_weekly_evaluates_only_the_week_end() -> None:
    frame = index_of("2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09")
    assert evaluation_dates(frame, doc_with("weekly")) == {pd.Timestamp("2026-01-09")}


def test_weekly_mid_week_frame_is_not_an_evaluation_day() -> None:
    # The paper cycle's frame always ends at the session being cycled. A
    # frame-relative "last day present" rule made Wednesday the week's end,
    # so a weekly strategy rebalanced every single trading day — different
    # trades and ~5x the costs versus its own backtest.
    frame = index_of("2026-01-05", "2026-01-06", "2026-01-07")
    assert evaluation_dates(frame, doc_with("weekly")) == set()


def test_weekly_holiday_friday_falls_back_to_thursday() -> None:
    # 2025-08-15 (Independence Day) is a Friday and not a session, so
    # Thursday is that ISO week's last listed session.
    frame = index_of("2025-08-11", "2025-08-12", "2025-08-13", "2025-08-14")
    assert evaluation_dates(frame, doc_with("weekly")) == {pd.Timestamp("2025-08-14")}


def test_weekly_across_iso_year_boundary_is_one_week() -> None:
    # 2025-12-29 .. 2026-01-02 all belong to ISO week (2026, 1). Keying by
    # calendar year instead of ISO year would evaluate twice.
    frame = index_of("2025-12-29", "2025-12-30", "2025-12-31", "2026-01-01", "2026-01-02")
    assert evaluation_dates(frame, doc_with("weekly")) == {pd.Timestamp("2026-01-02")}


def test_weekly_at_the_calendars_upper_bound() -> None:
    # The exchange calendar is precomputed and ends 31 Dec of next year, so
    # the lookahead from 2026-12-31 (a Thursday session, and the last
    # trading day of the year) queries past its bound. That must not raise:
    # it would break the one rebalance every weekly strategy needs most.
    frame = index_of("2026-12-28", "2026-12-29", "2026-12-30", "2026-12-31")
    assert evaluation_dates(frame, doc_with("weekly")) == {pd.Timestamp("2026-12-31")}


def test_weekly_single_listed_day_evaluates_on_that_day() -> None:
    frame = index_of("2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08", "2026-01-09")
    assert evaluation_dates(frame, doc_with("weekly", ["WED"])) == {pd.Timestamp("2026-01-07")}
