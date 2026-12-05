"""Change the travel date of a flight booking: pick a date, pick a flight, review the fare
difference, confirm, and read the updated booking and wallet."""

from dataclasses import dataclass
from datetime import date
from typing import TYPE_CHECKING, Self

import allure

from tests.core.assertions import first
from tests.ui.pages.base_page import testid, testid_with
from tests.ui.pages.portal_page import PortalPage

if TYPE_CHECKING:
    from tests.ui.pages.bookings_page import BookingsPage


@dataclass(frozen=True)
class FarePreview:
    """What the agent is shown before confirming. action: CHARGE, REFUND or NONE."""

    current_total: str
    new_total: str
    difference: str
    action: str
    message: str


@dataclass(frozen=True)
class ChangeResult:
    """The confirmation screen. action is the server's wallet_action: CHARGED, REFUNDED, NONE."""

    item_id: str
    departure: str
    total: str
    action: str
    message: str
    balance: float


class ChangeDatePage(PortalPage):
    SEARCH_OUTCOMES = (
        "change-options",
        "change-options-empty",
        "change-date-error",
        "change-search-error",
    )

    def __init__(self, driver, base_url: str, booking_id: str = "", **kwargs) -> None:
        super().__init__(driver, base_url, **kwargs)
        self.booking_id = booking_id
        self.path = f"/bookings/{booking_id}/change-date"

    def wait_loaded(self) -> Self:
        self.wait_for_any("change-current", "change-load-error")
        return self

    # ------------------------------------------------------------------ current booking
    def current_date(self) -> str:
        return self.text("change-current-date")

    def current_total(self) -> str:
        return self.text("change-current-total")

    def return_leg(self) -> str:
        return self.text("change-return-leg")

    # ------------------------------------------------------------------ new date
    @allure.step("look for flights on {new_date}")
    def search(self, new_date: date) -> str:
        """Submit a new date; return the outcome: change-options, change-options-empty,
        change-date-error (rejected in the portal) or change-search-error (from the server)."""
        self.set_input("change-date-input", new_date.isoformat())
        self.click("change-date-search")
        return self.wait_for_any(*self.SEARCH_OUTCOMES)

    def date_error(self) -> str:
        return self.text("change-date-error")

    def options(self) -> list[str]:
        return [card.get_attribute("data-item-id") or "" for card in self.find_all("change-option")]

    def has_options(self) -> bool:
        return bool(self.find_all("change-option"))

    @allure.step("choose flight {item_id}")
    def choose(self, item_id: str) -> FarePreview:
        shown = self.options()
        first([i for i in shown if i == item_id], f"option {item_id} (shown: {shown})")
        card = self.find(testid_with("change-option", "data-item-id", item_id))
        card.find_element(*testid("change-option-select")).click()
        return self.preview()

    def preview(self) -> FarePreview:
        action = self.find("change-preview-action")
        return FarePreview(
            current_total=self.text("change-preview-current-total"),
            new_total=self.text("change-preview-new-total"),
            difference=self.text("change-preview-difference"),
            action=action.get_attribute("data-action") or "",
            message=action.text.strip(),
        )

    # ------------------------------------------------------------------ confirm
    @allure.step("confirm the date change")
    def confirm(self) -> str:
        """Return the outcome: change-result or change-error."""
        self.click("change-confirm")
        return self.wait_for_any("change-result", "change-error")

    def error(self) -> str:
        return self.text("change-error")

    def result(self) -> ChangeResult:
        action = self.find("change-result-action")
        return ChangeResult(
            item_id=self.find("change-result-flight").get_attribute("data-item-id") or "",
            departure=self.text("change-result-date"),
            total=self.text("change-result-total"),
            action=action.get_attribute("data-action") or "",
            message=action.text.strip(),
            balance=float(self.find("change-result-balance").get_attribute("data-amount") or "nan"),
        )

    def back_to_bookings(self) -> "BookingsPage":
        from tests.ui.pages.bookings_page import BookingsPage

        self.click("change-result-bookings")
        return BookingsPage(self.driver, self.base_url).wait_loaded()
