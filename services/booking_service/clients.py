"""HTTP clients for the services booking-service depends on.

Each client turns transport problems into typed APIErrors, so the booking logic never sees
raw httpx exceptions. Supplier responses are validated against pydantic models: this is the
consumer side of the supplier contract, and a malformed body becomes SUPPLIER_BAD_RESPONSE
instead of a 500 deep inside the booking flow.
"""

import logging
from datetime import date, datetime
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ValidationError

from common.errors import APIError
from common.web import outbound_headers

log = logging.getLogger("clients")


class SupplierFlight(BaseModel):
    id: str
    kind: Literal["flight"] = "flight"
    flight_no: str
    airline: str
    origin: str
    destination: str
    origin_tz: str
    destination_tz: str
    depart_at: datetime
    arrive_at: datetime
    duration_minutes: int
    price: float
    currency: str
    seats_available: int
    international: bool


class SupplierHotel(BaseModel):
    id: str
    kind: Literal["hotel"] = "hotel"
    name: str
    city: str
    city_name: str
    country: str
    timezone: str
    stars: int
    price_per_night: float
    currency: str
    rooms_available: int
    international: bool


class SupplierQuote(BaseModel):
    item_id: str
    kind: Literal["flight", "hotel"]
    unit_price: float
    currency: str
    available: bool
    units_available: int
    item: SupplierFlight | SupplierHotel


class _FlightList(BaseModel):
    flights: list[SupplierFlight]


class _HotelList(BaseModel):
    hotels: list[SupplierHotel]


class _Reservation(BaseModel):
    item_id: str
    units_available: int


def _error_code(response: httpx.Response, fallback: str) -> tuple[str, str, Any]:
    try:
        error = response.json().get("error", {})
        return error.get("code", fallback), error.get("message", fallback), error.get("details")
    except (ValueError, AttributeError):
        return fallback, fallback, None


class _ServiceClient:
    name = "service"

    def __init__(self, base_url: str, headers: dict[str, str], timeout: float) -> None:
        self._http = httpx.Client(base_url=base_url, headers=headers, timeout=timeout)

    def _send(self, method: str, path: str, **kwargs: Any) -> httpx.Response:
        prefix = self.name.upper()
        try:
            response = self._http.request(method, path, headers=outbound_headers(), **kwargs)
        except httpx.TimeoutException as exc:
            log.warning("%s timeout on %s %s", self.name, method, path)
            raise APIError(
                504, f"{prefix}_TIMEOUT", f"{self.name} did not respond in time"
            ) from exc
        except httpx.TransportError as exc:
            raise APIError(502, f"{prefix}_UNAVAILABLE", f"{self.name} is unreachable") from exc
        if response.status_code >= 500:
            log.warning("%s returned %s on %s %s", self.name, response.status_code, method, path)
            raise APIError(502, f"{prefix}_ERROR", f"{self.name} failed ({response.status_code})")
        return response

    def _parse[M: BaseModel](self, response: httpx.Response, model: type[M]) -> M:
        try:
            return model.model_validate(response.json())
        except (ValueError, ValidationError) as exc:
            log.warning("%s sent an unparseable body: %.120s", self.name, response.text)
            raise APIError(
                502, f"{self.name.upper()}_BAD_RESPONSE", f"{self.name} sent an invalid response"
            ) from exc

    def _raise_for_client_error(self, response: httpx.Response) -> None:
        if response.status_code >= 400:
            code, message, details = _error_code(response, "UPSTREAM_ERROR")
            raise APIError(response.status_code, code, message, details)


class SupplierClient(_ServiceClient):
    name = "supplier"

    def __init__(self, base_url: str, api_key: str, timeout: float) -> None:
        super().__init__(base_url, {"X-Api-Key": api_key}, timeout)

    def search_flights(self, origin: str, destination: str, day: date) -> list[SupplierFlight]:
        response = self._send(
            "GET",
            "/flights/search",
            params={"origin": origin, "destination": destination, "date": day.isoformat()},
        )
        self._raise_for_client_error(response)
        return self._parse(response, _FlightList).flights

    def search_hotels(self, city: str) -> list[SupplierHotel]:
        response = self._send("GET", "/hotels/search", params={"city": city})
        self._raise_for_client_error(response)
        return self._parse(response, _HotelList).hotels

    def quote(self, item_id: str, quantity: int) -> SupplierQuote:
        response = self._send("POST", f"/inventory/{item_id}/quote", json={"quantity": quantity})
        self._raise_for_client_error(response)
        return self._parse(response, SupplierQuote)

    def reserve(self, item_id: str, quantity: int, booking_ref: str) -> None:
        response = self._send(
            "POST",
            f"/inventory/{item_id}/reserve",
            json={"quantity": quantity, "booking_ref": booking_ref},
        )
        self._raise_for_client_error(response)
        # A 200 that is not JSON means we cannot be sure the seat is held.
        self._parse(response, _Reservation)

    def release(self, item_id: str, quantity: int, booking_ref: str) -> None:
        response = self._send(
            "POST",
            f"/inventory/{item_id}/release",
            json={"quantity": quantity, "booking_ref": booking_ref},
        )
        self._raise_for_client_error(response)


class WalletClient(_ServiceClient):
    name = "wallet"

    def __init__(self, base_url: str, internal_token: str, timeout: float) -> None:
        super().__init__(base_url, {"X-Internal-Token": internal_token}, timeout)

    def _json(self, response: httpx.Response) -> dict[str, Any]:
        self._raise_for_client_error(response)
        return response.json()

    def create_wallet(self, agent_id: str, initial_balance: float) -> dict[str, Any]:
        payload = {"agent_id": agent_id, "initial_balance": initial_balance}
        return self._json(self._send("POST", "/wallets", json=payload))

    def get_wallet(self, agent_id: str) -> dict[str, Any]:
        return self._json(self._send("GET", f"/wallets/{agent_id}"))

    def transactions(self, agent_id: str, page: int, page_size: int) -> dict[str, Any]:
        params = {"page": page, "page_size": page_size}
        return self._json(self._send("GET", f"/wallets/{agent_id}/transactions", params=params))

    def _move(
        self,
        kind: str,
        agent_id: str,
        amount: float,
        reference: str,
        booking_ref: str,
        description: str,
    ) -> dict[str, Any]:
        payload = {
            "amount": amount,
            "reference": reference,
            "booking_ref": booking_ref,
            "description": description,
        }
        return self._json(self._send("POST", f"/wallets/{agent_id}/{kind}", json=payload))

    def debit(
        self, agent_id: str, amount: float, reference: str, booking_ref: str, description: str
    ) -> dict[str, Any]:
        return self._move("debit", agent_id, amount, reference, booking_ref, description)

    def refund(
        self, agent_id: str, amount: float, reference: str, booking_ref: str, description: str
    ) -> dict[str, Any]:
        return self._move("refund", agent_id, amount, reference, booking_ref, description)
