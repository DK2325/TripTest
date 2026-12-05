"""Seeded-bug switches.

Every deliberately planted defect is guarded by `is_active(Bug.X)`. With BUG_MODE unset or
"false" all guards are off and the services behave correctly. `BUGS=BUG-01,BUG-07` limits
bug mode to a subset, which is handy for demos and for proving a single test catches a
single bug. The catalogue lives in docs/SEEDED_BUGS.md.
"""

import os
from enum import StrEnum


class Bug(StrEnum):
    DOUBLE_DEBIT = "BUG-01"  # idempotent retry charges the wallet again
    REFUND_BOUNDARY = "BUG-02"  # exactly 72h / 24h fall into the wrong refund band
    IDOR = "BUG-03"  # any agent can read any booking by id
    STALE_PRICE = "BUG-04"  # fare change ignored, agent charged the old price
    RETURN_BEFORE_DEPARTURE = "BUG-05"  # search accepts return date before departure
    MIDNIGHT_ARRIVAL = "BUG-06"  # arrival date wrong when a flight lands after midnight
    OVERSELL_RACE = "BUG-07"  # non-atomic seat reservation oversells the last seat
    INFANT_WITHOUT_ADULT = "BUG-08"  # more infants than adults accepted
    PAGINATION_LAST = "BUG-09"  # paginated lists drop the last result
    CANCEL_REPEAT_REFUND = "BUG-10"  # cancelling twice refunds twice


def bug_mode_enabled() -> bool:
    return os.getenv("BUG_MODE", "false").strip().lower() == "true"


def _selected() -> set[str]:
    raw = os.getenv("BUGS", "").strip()
    return {item.strip().upper() for item in raw.split(",") if item.strip()}


def is_active(bug: Bug) -> bool:
    """True when bug mode is on and this bug is selected (all bugs if BUGS is empty)."""
    if not bug_mode_enabled():
        return False
    selected = _selected()
    return not selected or bug.value in selected


def active_bugs() -> list[str]:
    return [bug.value for bug in Bug if is_active(bug)]
