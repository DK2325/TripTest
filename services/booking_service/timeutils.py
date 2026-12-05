"""UTC <-> local time helpers. Storage is always UTC; display is the airport's local time."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from zoneinfo import ZoneInfo

from common.bugs import Bug, is_active

HOTEL_CHECK_IN = time(14, 0)
HOTEL_CHECK_OUT = time(11, 0)
AGENT_TIMEZONE = ZoneInfo("Asia/Kolkata")


@dataclass(frozen=True)
class LocalTimes:
    departure_local: datetime
    arrival_local: datetime

    @property
    def arrival_day_offset(self) -> int:
        """How many calendar days after the local departure date the flight lands."""
        return (self.arrival_local.date() - self.departure_local.date()).days


def flight_local_times(
    depart_utc: datetime, arrive_utc: datetime, origin_tz: str, destination_tz: str
) -> LocalTimes:
    departure_local = depart_utc.astimezone(ZoneInfo(origin_tz))
    arrival_local = arrive_utc.astimezone(ZoneInfo(destination_tz))
    if is_active(Bug.MIDNIGHT_ARRIVAL):
        # BUG-06: arrival date taken from the departure date; midnight rollover is lost.
        arrival_local = datetime.combine(departure_local.date(), arrival_local.timetz())
    return LocalTimes(departure_local, arrival_local)


def hotel_stay_utc(check_in: date, check_out: date, timezone: str) -> tuple[datetime, datetime]:
    zone = ZoneInfo(timezone)
    start = datetime.combine(check_in, HOTEL_CHECK_IN, tzinfo=zone).astimezone(UTC)
    end = datetime.combine(check_out, HOTEL_CHECK_OUT, tzinfo=zone).astimezone(UTC)
    return start, end


def agent_today(now: datetime) -> date:
    """Agents work in India; 'today' for date validation is the IST calendar day."""
    return now.astimezone(AGENT_TIMEZONE).date()
