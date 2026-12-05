"""Wallet balance and transactions."""

from typing import Self

from tests.ui.pages.portal_page import PortalPage


class WalletPage(PortalPage):
    path = "/wallet"

    def wait_loaded(self) -> Self:
        self.wait_for_any("wallet-balance", "wallet-error")
        return self

    def balance(self) -> float:
        return float(self.find("wallet-balance").get_attribute("data-amount") or "nan")

    def transaction_types(self) -> list[str]:
        return [row.text for row in self.find_all("wallet-txn-type")]
