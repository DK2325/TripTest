"""Booking orchestration across supplier and wallet.

Create:  validate -> idempotency check -> quote (price re-confirm) -> claim key (PENDING row)
         -> reserve inventory -> debit wallet -> CONFIRMED.
Each step after the claim compensates the earlier ones on failure, so a failed booking never
leaves a held seat or a charged wallet behind.
"""

import hashlib
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any

from booking_service import policy
from booking_service.clients import (
    SupplierClient,
    SupplierFlight,
    SupplierHotel,
    SupplierQuote,
    WalletClient,
)
from booking_service.models import Booking, BookingStatus, Passenger
from booking_service.repository import BookingRepository, DuplicateIdempotencyKey
from booking_service.schemas import BookingCreate, PassengerIn, RefundPreview, TravelDateChange
from booking_service.timeutils import agent_today, flight_local_times, hotel_stay_utc
from common.bugs import Bug, is_active
from common.clock import as_utc, to_db
from common.errors import APIError, validation_error

log = logging.getLogger("bookings")


def new_booking_id() -> str:
    return f"TC{uuid.uuid4().hex[:8].upper()}"


def request_fingerprint(request: BookingCreate) -> str:
    return hashlib.sha256(request.model_dump_json().encode()).hexdigest()


@dataclass(frozen=True)
class Itinerary:
    travel_start: datetime
    travel_end: datetime
    quantity: int
    details: dict[str, Any]


def flight_details(flight: SupplierFlight) -> dict[str, Any]:
    times = flight_local_times(
        flight.depart_at, flight.arrive_at, flight.origin_tz, flight.destination_tz
    )
    return {
        "flight_no": flight.flight_no,
        "airline": flight.airline,
        "origin": flight.origin,
        "destination": flight.destination,
        "departure_local": times.departure_local.isoformat(),
        "arrival_local": times.arrival_local.isoformat(),
        "arrival_day_offset": times.arrival_day_offset,
        "international": flight.international,
    }


@dataclass(frozen=True)
class Modification:
    booking: Booking
    previous_item_id: str
    previous_travel_start: datetime
    previous_total: Decimal
    new_total: Decimal
    fare_difference: Decimal
    wallet_action: str

    @classmethod
    def of(cls, booking: Booking, new_total: Decimal) -> "Modification":
        """Snapshot the booking before it changes. wallet_action follows the sign."""
        difference = new_total - booking.total_amount
        action = "CHARGED" if difference > 0 else "REFUNDED" if difference < 0 else "NONE"
        return cls(
            booking,
            booking.item_id,
            as_utc(booking.travel_start),
            booking.total_amount,
            new_total,
            difference,
            action,
        )

    @classmethod
    def unchanged(cls, booking: Booking) -> "Modification":
        return cls.of(booking, booking.total_amount)


def passengers_of(booking: Booking) -> list[PassengerIn]:
    """Stored passengers in request form, so the same validation rules apply to changes."""
    return [
        PassengerIn(
            type=p.pax_type,
            first_name=p.first_name,
            last_name=p.last_name,
            date_of_birth=p.date_of_birth,
            passport_number=p.passport_number,
            nationality=p.nationality,
        )
        for p in booking.passengers
    ]


def fare_changed(
    expected: Decimal, current: Decimal, new_total: Decimal, **extra: float
) -> APIError:
    return APIError(
        409,
        "FARE_CHANGED",
        "The fare changed since search. Confirm the new price to continue.",
        {
            "expected_unit_price": float(expected),
            "current_unit_price": float(current),
            "new_total": float(new_total),
            **extra,
        },
    )


@dataclass
class BookingService:
    repo: BookingRepository
    supplier: SupplierClient
    wallet: WalletClient

    # ------------------------------------------------------------------ create

    def create(
        self, agent_id: str, request: BookingCreate, idempotency_key: str, now: datetime
    ) -> tuple[Booking, bool]:
        """Returns (booking, replayed). replayed=True means an earlier identical request won."""
        counts = policy.count_passengers(request.passengers)
        fingerprint = request_fingerprint(request)
        # BUG-01: the idempotency key is dropped, so a retry is processed as a new booking.
        key = None if is_active(Bug.DOUBLE_DEBIT) else idempotency_key
        if key and (existing := self.repo.find_by_idempotency_key(agent_id, key)):
            return self._replay(existing, fingerprint), True

        quantity = counts.seated if request.type == "flight" else request.rooms
        quote = self.supplier.quote(request.item_id, quantity)
        itinerary = self._itinerary(request, quote, counts, now)
        unit_price = self._confirmed_price(request, quote, counts, itinerary)
        total = self._total(request, unit_price, counts, itinerary)

        booking = self._new_booking(
            agent_id, request, key, fingerprint, unit_price, total, itinerary, now
        )
        try:
            self.repo.add_pending(booking)
        except DuplicateIdempotencyKey:
            existing = self.repo.find_by_idempotency_key(agent_id, idempotency_key)
            if existing is None:
                raise
            return self._replay(existing, fingerprint), True

        self._reserve_and_charge(booking)
        booking.status = BookingStatus.CONFIRMED
        booking.updated_at = to_db(now)
        self.repo.save(booking)
        log.info("booking %s confirmed for %s total=%s", booking.id, agent_id, total)
        return booking, False

    def _replay(self, existing: Booking, fingerprint: str) -> Booking:
        if existing.request_hash != fingerprint:
            raise APIError(
                422,
                "IDEMPOTENCY_KEY_REUSED",
                "This Idempotency-Key was already used with a different request body",
            )
        if existing.status == BookingStatus.PENDING:
            raise APIError(409, "IDEMPOTENCY_IN_PROGRESS", "The original request is still running")
        return existing

    def _itinerary(
        self,
        request: BookingCreate,
        quote: SupplierQuote,
        counts: policy.PassengerCounts,
        now: datetime,
    ) -> Itinerary:
        item = quote.item
        if item.kind != request.type:
            raise validation_error("item_id", f"{request.item_id} is not a {request.type}")
        if isinstance(item, SupplierFlight):
            start, end = item.depart_at, item.arrive_at
            quantity, details = counts.seated, flight_details(item)
            nights = 0
        else:
            nights = policy.validate_stay(request.check_in, request.check_out, agent_today(now))
            start, end = hotel_stay_utc(request.check_in, request.check_out, item.timezone)  # type: ignore[arg-type]
            quantity, details = request.rooms, self._hotel_details(item, request, nights)
        if start <= now:
            raise validation_error("item_id", "This trip has already started")
        policy.validate_ages(request.passengers, start.date())
        if item.international:
            policy.validate_passports(request.passengers)
        details["nights"] = nights
        return Itinerary(start, end, quantity, details)

    @staticmethod
    def _hotel_details(hotel: SupplierHotel, request: BookingCreate, nights: int) -> dict[str, Any]:
        return {
            "hotel_name": hotel.name,
            "city": hotel.city,
            "city_name": hotel.city_name,
            "check_in": request.check_in.isoformat() if request.check_in else None,
            "check_out": request.check_out.isoformat() if request.check_out else None,
            "rooms": request.rooms,
            "international": hotel.international,
        }

    def _total(
        self,
        request: BookingCreate,
        unit_price: Decimal,
        counts: policy.PassengerCounts,
        itinerary: Itinerary,
    ) -> Decimal:
        if request.type == "flight":
            return policy.flight_total(unit_price, counts)
        return policy.hotel_total(unit_price, itinerary.details["nights"], request.rooms)

    def _confirmed_price(
        self,
        request: BookingCreate,
        quote: SupplierQuote,
        counts: policy.PassengerCounts,
        itinerary: Itinerary,
    ) -> Decimal:
        self._check_availability(quote, itinerary.quantity)
        current = policy.money(quote.unit_price)
        expected = policy.money(request.expected_unit_price)
        if current == expected:
            return current
        if is_active(Bug.STALE_PRICE):
            return expected  # BUG-04: charges the stale search price
        raise fare_changed(expected, current, self._total(request, current, counts, itinerary))

    @staticmethod
    def _check_availability(quote: SupplierQuote, quantity: int) -> None:
        if not quote.available or quote.units_available < quantity:
            raise APIError(409, "SOLD_OUT", "Not enough seats or rooms left for this booking")

    def _new_booking(
        self,
        agent_id: str,
        request: BookingCreate,
        key: str | None,
        fingerprint: str,
        unit_price: Decimal,
        total: Decimal,
        itinerary: Itinerary,
        now: datetime,
    ) -> Booking:
        booking = Booking(
            id=new_booking_id(),
            agent_id=agent_id,
            type=request.type,
            item_id=request.item_id,
            status=BookingStatus.PENDING,
            currency="INR",
            unit_price=unit_price,
            quantity=itinerary.quantity,
            total_amount=total,
            travel_start=to_db(itinerary.travel_start),
            travel_end=to_db(itinerary.travel_end),
            details=itinerary.details,
            idempotency_key=key,
            request_hash=fingerprint,
            created_at=to_db(now),
            updated_at=to_db(now),
            modification_count=0,
        )
        booking.passengers = [
            Passenger(
                pax_type=p.type.value,
                first_name=p.first_name,
                last_name=p.last_name,
                date_of_birth=p.date_of_birth,
                passport_number=p.passport_number,
                nationality=p.nationality.upper(),
            )
            for p in request.passengers
        ]
        return booking

    def _reserve_and_charge(self, booking: Booking) -> None:
        try:
            self.supplier.reserve(booking.item_id, booking.quantity, booking.id)
        except APIError:
            self.repo.delete(booking)
            raise
        try:
            self.wallet.debit(
                booking.agent_id,
                float(booking.total_amount),
                reference=booking.id,
                booking_ref=booking.id,
                description=f"Booking {booking.id} ({booking.type})",
            )
        except APIError:
            self._release_quietly(booking.item_id, booking.quantity, booking.id)
            self.repo.delete(booking)
            raise

    def _release_quietly(self, item_id: str, quantity: int, booking_id: str) -> None:
        try:
            self.supplier.release(item_id, quantity, booking_id)
        except APIError as exc:  # never hide the original failure behind a cleanup failure
            log.error("could not release %s for %s: %s", item_id, booking_id, exc.code)

    # ------------------------------------------------------------------ read / cancel

    def get(self, agent_id: str, booking_id: str) -> Booking:
        if is_active(Bug.IDOR):
            booking = self.repo.get_any(booking_id)  # BUG-03: ownership not checked
        else:
            booking = self.repo.get_for_agent(agent_id, booking_id)
        if booking is None or booking.status == BookingStatus.PENDING:
            raise APIError(404, "BOOKING_NOT_FOUND", f"Booking {booking_id} not found")
        return booking

    def refund_preview(self, agent_id: str, booking_id: str, now: datetime) -> RefundPreview:
        booking = self.get(agent_id, booking_id)
        if booking.status == BookingStatus.CANCELLED:
            raise APIError(409, "ALREADY_CANCELLED", "Booking is already cancelled")
        return self._preview(booking, now)

    def _preview(self, booking: Booking, now: datetime) -> RefundPreview:
        travel_start = as_utc(booking.travel_start)
        percentage = policy.refund_percentage(travel_start, now)
        return RefundPreview(
            booking_id=booking.id,
            total_amount=float(booking.total_amount),
            hours_before_travel=round((travel_start - now).total_seconds() / 3600, 2),
            refund_percentage=percentage,
            refund_amount=float(policy.refund_amount(booking.total_amount, percentage)),
            policy=policy.REFUND_POLICY_TEXT,
        )

    def _owned_booking(self, agent_id: str, booking_id: str) -> Booking:
        """Ownership-checked lookup for writes; foreign and missing ids look the same (404)."""
        booking = self.repo.get_for_agent(agent_id, booking_id)
        if booking is None or booking.status == BookingStatus.PENDING:
            raise APIError(404, "BOOKING_NOT_FOUND", f"Booking {booking_id} not found")
        return booking

    def cancel(self, agent_id: str, booking_id: str, now: datetime) -> Booking:
        booking = self._owned_booking(agent_id, booking_id)
        repeat = booking.status == BookingStatus.CANCELLED
        if repeat and not is_active(Bug.CANCEL_REPEAT_REFUND):
            raise APIError(409, "ALREADY_CANCELLED", "Booking is already cancelled")
        if as_utc(booking.travel_start) <= now:
            raise APIError(422, "TRAVEL_STARTED", "Trips that have started cannot be cancelled")

        preview = self._preview(booking, now)
        refund = policy.money(preview.refund_amount)
        reference = f"{booking.id}:CANCEL"
        if repeat:
            reference = f"{reference}:{uuid.uuid4().hex[:6]}"  # BUG-10: dedupe defeated
        if refund > 0:
            self.wallet.refund(
                agent_id,
                float(refund),
                reference=reference,
                booking_ref=booking.id,
                description=f"Refund {preview.refund_percentage}% for {booking.id}",
            )
        self._release_quietly(booking.item_id, booking.quantity, booking.id)
        booking.status = BookingStatus.CANCELLED
        previous = (booking.refund_amount or Decimal(0)) if repeat else Decimal(0)
        booking.refund_amount = refund + previous
        booking.cancelled_at = to_db(now)
        booking.updated_at = to_db(now)
        self.repo.save(booking)
        log.info(
            "booking %s cancelled, refund %s (%s%%)", booking.id, refund, preview.refund_percentage
        )
        return booking

    # ------------------------------------------------------------------ change travel date

    def modify_travel_date(
        self, agent_id: str, booking_id: str, request: TravelDateChange, now: datetime
    ) -> Modification:
        """Move a flight booking to another flight on the same route.

        Order: validate -> quote and re-confirm fare -> reserve new seats -> settle the
        difference -> release old seats -> save. A failure before the last two steps leaves
        the booking untouched and releases anything it reserved.
        """
        booking = self._owned_booking(agent_id, booking_id)
        self._ensure_changeable(booking)
        if request.new_item_id == booking.item_id:
            return Modification.unchanged(booking)  # repeated request: safe no-op
        policy.validate_change_window(as_utc(booking.travel_start), now)

        passengers = passengers_of(booking)
        counts = policy.count_passengers(passengers)
        quote = self.supplier.quote(request.new_item_id, counts.seated)
        flight = self._target_flight(booking, quote, now)
        policy.validate_ages(passengers, flight.depart_at.date())
        if flight.international:
            policy.validate_passports(passengers)
        self._check_availability(quote, counts.seated)
        unit_price = self._confirm_change_fare(booking, quote, request, counts)

        new_total = policy.flight_total(unit_price, counts)
        number = (booking.modification_count or 0) + 1
        self.supplier.reserve(flight.id, counts.seated, booking.id)
        try:
            self._settle_difference(booking, new_total - booking.total_amount, number)
        except APIError:
            self._release_quietly(flight.id, counts.seated, booking.id)
            raise
        self._release_quietly(booking.item_id, booking.quantity, booking.id)

        result = Modification.of(booking, new_total)
        self._apply_change(booking, flight, unit_price, new_total, number, now)
        log.info(
            "booking %s moved %s -> %s, difference %s",
            booking.id,
            result.previous_item_id,
            flight.id,
            result.fare_difference,
        )
        return result

    @staticmethod
    def _ensure_changeable(booking: Booking) -> None:
        if booking.status == BookingStatus.CANCELLED:
            raise APIError(409, "ALREADY_CANCELLED", "Booking is already cancelled")
        if booking.type != "flight":
            raise APIError(
                422, "MODIFICATION_NOT_SUPPORTED", "Only flight bookings can change travel date"
            )

    @staticmethod
    def _target_flight(booking: Booking, quote: SupplierQuote, now: datetime) -> SupplierFlight:
        flight = quote.item
        if not isinstance(flight, SupplierFlight):
            raise validation_error("new_item_id", f"{quote.item_id} is not a flight")
        route = (booking.details["origin"], booking.details["destination"])
        if (flight.origin, flight.destination) != route:
            raise validation_error(
                "new_item_id", f"The new flight must be on the same route ({route[0]}-{route[1]})"
            )
        if flight.depart_at <= now:
            raise validation_error("new_item_id", "The new flight has already departed")
        return flight

    @staticmethod
    def _confirm_change_fare(
        booking: Booking,
        quote: SupplierQuote,
        request: TravelDateChange,
        counts: policy.PassengerCounts,
    ) -> Decimal:
        current = policy.money(quote.unit_price)
        expected = policy.money(request.expected_unit_price)
        if current == expected:
            return current
        new_total = policy.flight_total(current, counts)
        raise fare_changed(
            expected, current, new_total, fare_difference=float(new_total - booking.total_amount)
        )

    def _settle_difference(self, booking: Booking, difference: Decimal, number: int) -> None:
        """Debit or refund the fare difference. The reference makes a retry a no-op."""
        if difference == 0:
            return
        move = self.wallet.debit if difference > 0 else self.wallet.refund
        move(
            booking.agent_id,
            float(abs(difference)),
            reference=f"{booking.id}:MOD{number}",
            booking_ref=booking.id,
            description=f"Fare difference for {booking.id} date change",
        )

    def _apply_change(
        self,
        booking: Booking,
        flight: SupplierFlight,
        unit_price: Decimal,
        total: Decimal,
        number: int,
        now: datetime,
    ) -> None:
        booking.item_id = flight.id
        booking.unit_price = unit_price
        booking.total_amount = total
        booking.travel_start = to_db(flight.depart_at)
        booking.travel_end = to_db(flight.arrive_at)
        booking.details = {**flight_details(flight), "nights": 0}
        booking.modification_count = number
        booking.updated_at = to_db(now)
        self.repo.save(booking)
