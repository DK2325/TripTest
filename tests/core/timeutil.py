"""Time helpers. Agents work in IST; supplier/booking timestamps are UTC."""

from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")


def ist_today() -> date:
    """Seeded inventory and date validation use the agent's (IST) calendar day."""
    return datetime.now(IST).date()


def at_local(day: date, hhmm: str, tz: str = "Asia/Kolkata") -> datetime:
    """Aware datetime for a wall-clock time in a zone, e.g. at_local(d, "23:10")."""
    hour, minute = (int(part) for part in hhmm.split(":"))
    return datetime.combine(day, time(hour, minute), tzinfo=ZoneInfo(tz))


def utc(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def local_date(value: str | datetime, tz: str = "Asia/Kolkata") -> date:
    instant = utc(value) if isinstance(value, str) else value
    return instant.astimezone(ZoneInfo(tz)).date()
