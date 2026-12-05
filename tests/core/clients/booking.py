from datetime import datetime
from typing import Any

import requests

from tests.core.clients.base import MOCK_NOW_HEADER, BaseClient
from tests.data.factories import idempotency_key


def mock_now(at: datetime | None) -> dict[str, str]:
    return {MOCK_NOW_HEADER: at.isoformat()} if at else {}


class BookingClient(BaseClient):
    """Agent-facing API. `as_agent(token)` returns a copy that sends the bearer token."""

    service = "booking"

    def __init__(
        self, base_url: str, timeout: float = 15, admin_token: str = "", token: str | None = None
    ) -> None:
        headers = {"Authorization": f"Bearer {token}"} if token else {}
        super().__init__(base_url, headers, timeout)
        self.admin_token = admin_token
        self.token = token

    def as_agent(self, token: str) -> "BookingClient":
        return BookingClient(self.base_url, self.timeout, self.admin_token, token)

    # ---------------------------------------------------------------- auth / admin
    def health(self) -> requests.Response:
        return self.get("/health")

    def login(self, email: str, password: str) -> requests.Response:
        return self.post("/auth/login", json={"email": email, "password": password})

    def me(self) -> requests.Response:
        return self.get("/auth/me")

    def create_agent(
        self, payload: dict[str, Any], admin_token: str | None = None
    ) -> requests.Response:
        token = self.admin_token if admin_token is None else admin_token
        return self.post("/admin/agents", json=payload, headers={"X-Admin-Token": token})

    # ---------------------------------------------------------------- search
    def search_flights(self, at: datetime | None = None, **params: Any) -> requests.Response:
        return self.get("/flights/search", params=params, headers=mock_now(at))

    def search_hotels(self, at: datetime | None = None, **params: Any) -> requests.Response:
        return self.get("/hotels/search", params=params, headers=mock_now(at))

    # ---------------------------------------------------------------- bookings
    def create_booking(
        self,
        body: dict[str, Any],
        key: str | None = "auto",
        at: datetime | None = None,
    ) -> requests.Response:
        """key="auto" sends a fresh Idempotency-Key; None sends no header at all."""
        headers = mock_now(at)
        if key is not None:
            headers["Idempotency-Key"] = idempotency_key() if key == "auto" else key
        return self.post("/bookings", json=body, headers=headers)

    def list_bookings(self, **params: Any) -> requests.Response:
        return self.get("/bookings", params=params)

    def get_booking(self, booking_id: str) -> requests.Response:
        return self.get(f"/bookings/{booking_id}")

    def refund_preview(self, booking_id: str, at: datetime | None = None) -> requests.Response:
        return self.get(f"/bookings/{booking_id}/refund-preview", headers=mock_now(at))

    def cancel(self, booking_id: str, at: datetime | None = None) -> requests.Response:
        return self.post(f"/bookings/{booking_id}/cancel", headers=mock_now(at))

    def modify_travel_date(
        self,
        booking_id: str,
        new_item_id: str,
        expected_unit_price: float,
        at: datetime | None = None,
    ) -> requests.Response:
        body = {"new_item_id": new_item_id, "expected_unit_price": expected_unit_price}
        return self.patch(f"/bookings/{booking_id}/travel-date", json=body, headers=mock_now(at))

    # ---------------------------------------------------------------- wallet view
    def wallet(self) -> requests.Response:
        return self.get("/wallet")

    def transactions(self, **params: Any) -> requests.Response:
        return self.get("/wallet/transactions", params=params)
