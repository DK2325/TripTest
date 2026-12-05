from datetime import datetime
from typing import Any

import requests

from tests.core.clients.base import BaseClient


class SupplierClient(BaseClient):
    """Mock supplier API, including the test-support admin and behaviour-control routes."""

    service = "supplier"

    def __init__(self, base_url: str, api_key: str, timeout: float = 15) -> None:
        super().__init__(base_url, {"X-Api-Key": api_key}, timeout)

    def health(self) -> requests.Response:
        return self.get("/health")

    def search_flights(self, origin: str, destination: str, date: str) -> requests.Response:
        params = {"origin": origin, "destination": destination, "date": date}
        return self.get("/flights/search", params=params)

    def search_hotels(self, city: str) -> requests.Response:
        return self.get("/hotels/search", params={"city": city})

    def get_item(self, item_id: str) -> requests.Response:
        return self.get(f"/inventory/{item_id}")

    def quote(self, item_id: str, quantity: int = 1) -> requests.Response:
        return self.post(f"/inventory/{item_id}/quote", json={"quantity": quantity})

    def reserve(self, item_id: str, quantity: int, booking_ref: str) -> requests.Response:
        body = {"quantity": quantity, "booking_ref": booking_ref}
        return self.post(f"/inventory/{item_id}/reserve", json=body)

    def release(self, item_id: str, quantity: int, booking_ref: str) -> requests.Response:
        body = {"quantity": quantity, "booking_ref": booking_ref}
        return self.post(f"/inventory/{item_id}/release", json=body)

    # ---------------------------------------------------------------- test support
    def create_flight(self, depart_at: datetime, **fields: Any) -> requests.Response:
        return self.post("/admin/flights", json={"depart_at": depart_at.isoformat(), **fields})

    def create_hotel(self, **fields: Any) -> requests.Response:
        return self.post("/admin/hotels", json=fields)

    def set_behaviour(
        self, mode: str, target: str = "*", delay_seconds: float | None = None
    ) -> requests.Response:
        body: dict[str, Any] = {"mode": mode, "target": target}
        if delay_seconds is not None:
            body["delay_seconds"] = delay_seconds
        return self.post("/control/behaviour", json=body)

    def clear_behaviour(self, target: str | None = None) -> requests.Response:
        return self.delete("/control/behaviour", params={"target": target} if target else None)

    def behaviour(self) -> requests.Response:
        return self.get("/control/behaviour")
