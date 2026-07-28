"""DSL schedule semantics (G-dsl-semantics §4), shared by backtest and
paper cycle: daily = every listed trading day; weekly = the last listed
day of each ISO week that is a trading day."""

import pandas as pd

from algotrader.backend.domain.dsl import StrategyDoc

_WEEKDAY_CODES = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")


def evaluation_dates(index: pd.DatetimeIndex, doc: StrategyDoc) -> set[pd.Timestamp]:
    listed = {ts for ts in index if _WEEKDAY_CODES[ts.weekday()] in doc.schedule.days}
    if doc.schedule.frequency == "daily":
        return listed
    by_week: dict[tuple[int, int], pd.Timestamp] = {}
    for ts in sorted(listed):
        iso = ts.isocalendar()
        by_week[(iso.year, iso.week)] = ts  # last listed day wins
    return set(by_week.values())
