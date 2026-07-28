"""Raw bhavcopy archive on disk — what price data actually exists.

The archive lags the calendar (weekends, holidays, and the operator's
fetch cadence). Both the API (to bound date pickers and reject
unrunnable backtests) and the worker (whose fan-out trigger is data
availability) need to know how far it reaches.
"""

import re
from datetime import date, datetime
from pathlib import Path

from quantos_core.data import extract_bc_csv, load_bhavcopy, parse_bc_csv, pr_url
from quantos_core.data.corporate_actions import has_price_effect_risk

_ARCHIVE_NAME = re.compile(r"BhavCopy_NSE_CM_0_0_0_(\d{8})_F_0000\.csv\.zip$")


def latest_archived_session(archive_dir: Path) -> date | None:
    """Newest session in the raw archive, or None when it is empty."""
    latest: date | None = None
    if not archive_dir.is_dir():
        return None
    for entry in archive_dir.iterdir():
        match = _ARCHIVE_NAME.match(entry.name)
        if match:
            session = datetime.strptime(match.group(1), "%Y%m%d").date()
            if latest is None or session > latest:
                latest = session
    return latest


def symbols_with_unpriceable_actions(pr_dir: Path, sessions: list[date]) -> frozenset[str]:
    """Symbols whose corporate action in the window has no computable factor.

    A demerger, buy-back or rights issue moves the price by an amount NSE's
    record does not state, so the engine refuses to adjust and its quality
    gate halts on the resulting jump (ADR-045 — never serve prices with a
    missed corporate action). That is right for a curated book, but a
    500-name two-year window almost always contains one, which would mean
    no backtest could ever run. Excluding those names keeps every remaining
    series honestly adjusted instead of relaxing the gate.
    """
    in_window = set(sessions)
    risky: set[str] = set()
    for session in sessions:
        path = pr_dir / pr_url(session).rsplit("/", 1)[-1]
        if not path.is_file():
            continue
        for record in parse_bc_csv(extract_bc_csv(path.read_bytes())):
            if record.ex_date in in_window and has_price_effect_risk(record):
                risky.add(record.symbol)
    return frozenset(risky)


def symbols_trading_on(archive_dir: Path, session: date) -> frozenset[str]:
    """Equity symbols with a published close on ``session``.

    A backtest applies today's index membership to a past window, so the
    list always contains companies that listed part-way through it (ABDL
    has no close on 2024-07-01). The price frame's quality gate rejects
    any hole, so those members must be excluded up front rather than
    discovered as a failure. Empty when the session is not archived — the
    caller then keeps the full list and lets the loader speak.
    """
    path = archive_dir / f"BhavCopy_NSE_CM_0_0_0_{session.strftime('%Y%m%d')}_F_0000.csv.zip"
    if not path.is_file():
        return frozenset()
    return frozenset(str(s) for s in load_bhavcopy(path.read_bytes()).equities.index)
