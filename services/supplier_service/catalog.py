"""Static reference data and the seed generator for supplier inventory."""

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from zoneinfo import ZoneInfo

from supplier_service.models import Flight, Hotel

HOME_COUNTRY = "IN"

AIRPORTS: dict[str, tuple[str, str]] = {
    "DEL": ("Asia/Kolkata", "IN"),
    "BOM": ("Asia/Kolkata", "IN"),
    "BLR": ("Asia/Kolkata", "IN"),
    "GOI": ("Asia/Kolkata", "IN"),
    "DXB": ("Asia/Dubai", "AE"),
    "SIN": ("Asia/Singapore", "SG"),
    "BKK": ("Asia/Bangkok", "TH"),
}


@dataclass(frozen=True)
class Schedule:
    flight_no: str
    airline: str
    origin: str
    destination: str
    depart_local: str  # HH:MM at origin
    duration_min: int
    base_price: int


# Late-evening departures (IJ-2175, AB-995, LC-511, SS-316) land after local midnight:
# they exist to exercise the timezone / day-rollover logic.
SCHEDULES = [
    Schedule("IJ-201", "IndiJet", "DEL", "BOM", "06:00", 130, 4800),
    Schedule("AB-805", "Air Bharat", "DEL", "BOM", "13:30", 135, 5600),
    Schedule("IJ-2175", "IndiJet", "DEL", "BOM", "23:10", 135, 4300),
    Schedule("IJ-202", "IndiJet", "BOM", "DEL", "07:00", 135, 4900),
    Schedule("AB-806", "Air Bharat", "BOM", "DEL", "18:00", 130, 5400),
    Schedule("GW-511", "Gulf Wings", "DEL", "DXB", "04:15", 225, 14500),
    Schedule("AB-995", "Air Bharat", "DEL", "DXB", "22:30", 225, 13200),
    Schedule("GW-512", "Gulf Wings", "DXB", "DEL", "09:40", 205, 15000),
    Schedule("IJ-1005", "IndiJet", "BLR", "SIN", "07:15", 255, 12800),
    Schedule("LC-511", "Lion City Air", "BLR", "SIN", "23:35", 260, 16400),
    Schedule("LC-502", "Lion City Air", "SIN", "BLR", "08:10", 270, 15900),
    Schedule("SS-316", "Siam Sky", "DEL", "BKK", "23:55", 255, 17100),
]

HOTELS = [
    ("HT-GOI-01", "Sea Breeze Resort", "GOI", "Goa", "IN", 5, 9800),
    ("HT-GOI-02", "Palm Grove Inn", "GOI", "Goa", "IN", 3, 3900),
    ("HT-GOI-03", "Candolim Beach Suites", "GOI", "Goa", "IN", 4, 6200),
    ("HT-DXB-01", "Marina Pearl Hotel", "DXB", "Dubai", "AE", 5, 18500),
    ("HT-DXB-02", "Desert Rose Suites", "DXB", "Dubai", "AE", 4, 11200),
    ("HT-DXB-03", "Creekside Business Hotel", "DXB", "Dubai", "AE", 3, 7400),
    ("HT-BKK-01", "Riverside Orchid Hotel", "BKK", "Bangkok", "TH", 5, 8900),
    ("HT-BKK-02", "Sukhumvit Central Inn", "BKK", "Bangkok", "TH", 3, 3300),
    ("HT-BKK-03", "Lotus Garden Residence", "BKK", "Bangkok", "TH", 4, 5600),
]

SEED_DAYS = 60
SEATS_PER_FLIGHT = 180
ROOMS_PER_HOTEL = 400


def money(value: Decimal | float | int) -> Decimal:
    return Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def is_international(origin: str, destination: str) -> bool:
    return AIRPORTS[origin][1] != HOME_COUNTRY or AIRPORTS[destination][1] != HOME_COUNTRY


def build_flight(schedule: Schedule, local_day: date, seats: int = SEATS_PER_FLIGHT) -> Flight:
    origin_tz = AIRPORTS[schedule.origin][0]
    hour, minute = (int(part) for part in schedule.depart_local.split(":"))
    depart_local = datetime(
        local_day.year, local_day.month, local_day.day, hour, minute, tzinfo=ZoneInfo(origin_tz)
    )
    depart_utc = depart_local.astimezone(UTC)
    arrive_utc = depart_utc + timedelta(minutes=schedule.duration_min)
    # Deterministic day-to-day price variation (0-14%) so sorting has something to sort.
    variation = (local_day.toordinal() * 7 + sum(map(ord, schedule.flight_no))) % 15
    price = money(Decimal(schedule.base_price) * (Decimal(100 + variation) / 100))
    return Flight(
        id=f"FL-{schedule.flight_no.replace('-', '')}-{local_day:%Y%m%d}",
        flight_no=schedule.flight_no,
        airline=schedule.airline,
        origin=schedule.origin,
        destination=schedule.destination,
        origin_tz=origin_tz,
        destination_tz=AIRPORTS[schedule.destination][0],
        depart_at=depart_utc.replace(tzinfo=None),
        arrive_at=arrive_utc.replace(tzinfo=None),
        depart_local_date=local_day,
        price=price,
        seats_total=seats,
        seats_available=seats,
        international=is_international(schedule.origin, schedule.destination),
    )


def seed_flights(start: date, days: int = SEED_DAYS) -> list[Flight]:
    return [
        build_flight(schedule, start + timedelta(days=offset))
        for offset in range(1, days + 1)
        for schedule in SCHEDULES
    ]


def seed_hotels() -> list[Hotel]:
    city_tz = {"GOI": "Asia/Kolkata", "DXB": "Asia/Dubai", "BKK": "Asia/Bangkok"}
    return [
        Hotel(
            id=hotel_id,
            name=name,
            city=city,
            city_name=city_name,
            country=country,
            timezone=city_tz[city],
            stars=stars,
            price_per_night=money(price),
            rooms_total=ROOMS_PER_HOTEL,
            rooms_available=ROOMS_PER_HOTEL,
            international=country != HOME_COUNTRY,
        )
        for hotel_id, name, city, city_name, country, stars, price in HOTELS
    ]
