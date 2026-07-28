"""DSL schedule semantics (G-dsl-semantics §4), shared by backtest and
paper cycle: daily = every listed trading day; weekly = the last listed
trading session of each ISO week.

"Last of the week" is decided against the exchange calendar, never
against the price frame. The paper cycle's frame always ends at the
session being cycled, so a frame-relative rule would make every day
look like its week's last day — turning "weekly" into "daily" in live
paper trading while the same strategy's backtest rebalanced weekly.
"""

from datetime import date, timedelta

import pandas as pd

from algotrader.backend.domain.dsl import StrategyDoc
from quantos_core.utils.trading_calendar import is_trading_session

_WEEKDAY_CODES = ("MON", "TUE", "WED", "THU", "FRI", "SAT", "SUN")


def _is_week_end(day: date, listed_days: frozenset[str]) -> bool:
    """True when no later listed session remains in ``day``'s ISO week."""
    iso_weekday = day.isoweekday()  # MON=1 .. SUN=7
    for offset in range(1, 8 - iso_weekday):
        later = day + timedelta(days=offset)
        if _WEEKDAY_CODES[later.weekday()] in listed_days and is_trading_session(later):
            return False
    return True


def evaluation_dates(index: pd.DatetimeIndex, doc: StrategyDoc) -> set[pd.Timestamp]:
    listed_days = frozenset(doc.schedule.days)
    listed = {ts for ts in index if _WEEKDAY_CODES[ts.weekday()] in listed_days}
    if doc.schedule.frequency == "daily":
        return listed
    return {ts for ts in listed if _is_week_end(ts.date(), listed_days)}
