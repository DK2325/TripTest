from typing import Any

import requests

from tests.core.clients.base import BaseClient


class WalletClient(BaseClient):
    """Internal wallet-service API (service-to-service, X-Internal-Token)."""

    service = "wallet"

    def __init__(self, base_url: str, internal_token: str, timeout: float = 15) -> None:
        super().__init__(base_url, {"X-Internal-Token": internal_token}, timeout)

    def health(self) -> requests.Response:
        return self.get("/health")

    def create_wallet(self, agent_id: str, initial_balance: float = 0) -> requests.Response:
        return self.post(
            "/wallets", json={"agent_id": agent_id, "initial_balance": initial_balance}
        )

    def get_wallet(self, agent_id: str) -> requests.Response:
        return self.get(f"/wallets/{agent_id}")

    def _move(
        self,
        kind: str,
        agent_id: str,
        amount: float,
        reference: str,
        booking_ref: str | None,
        **extra: Any,
    ) -> requests.Response:
        body = {"amount": amount, "reference": reference, "booking_ref": booking_ref, **extra}
        return self.post(f"/wallets/{agent_id}/{kind}", json=body)

    def debit(
        self, agent_id: str, amount: float, reference: str, booking_ref: str | None = None
    ) -> requests.Response:
        return self._move("debit", agent_id, amount, reference, booking_ref)

    def refund(
        self, agent_id: str, amount: float, reference: str, booking_ref: str | None = None
    ) -> requests.Response:
        return self._move("refund", agent_id, amount, reference, booking_ref)

    def topup(self, agent_id: str, amount: float, reference: str) -> requests.Response:
        return self._move("topup", agent_id, amount, reference, None)

    def transactions(self, agent_id: str, **params: Any) -> requests.Response:
        return self.get(f"/wallets/{agent_id}/transactions", params=params)
