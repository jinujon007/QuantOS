"""Raw bhavcopy archive on disk — what price data actually exists.

The archive lags the calendar (weekends, holidays, and the operator's
fetch cadence). Both the API (to bound date pickers and reject
unrunnable backtests) and the worker (whose fan-out trigger is data
availability) need to know how far it reaches.
"""

import re
from datetime import date, datetime
from pathlib import Path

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
