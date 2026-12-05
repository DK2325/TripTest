"""Booking form, including the fare-change dialog it can raise."""

from datetime import date
from typing import Self

import allure

from tests.ui.pages.bookings_page import BookingsPage
from tests.ui.pages.portal_page import PortalPage


class BookingPage(PortalPage):
    path = "/book"
    OUTCOMES = ("booking-success", "booking-error", "fare-change-dialog")

    def wait_loaded(self) -> Self:
        self.find("booking-form")
        return self

    def summary_total(self) -> str:
        return self.text("booking-summary-total")

    def fill_passenger(
        self,
        index: int,
        first_name: str,
        last_name: str,
        date_of_birth: date,
        passport: str | None = None,
    ) -> Self:
        with allure.step(f"passenger {index + 1}: {first_name} {last_name}"):
            self.fill(f"pax-{index}-first-name", first_name)
            self.fill(f"pax-{index}-last-name", last_name)
            self.set_input(f"pax-{index}-date-of-birth", date_of_birth.isoformat())
            if passport:
                self.fill(f"pax-{index}-passport-number", passport)
        return self

    @allure.step("confirm and pay")
    def confirm(self) -> str:
        """Submit; return the outcome: booking-success, booking-error or fare-change-dialog."""
        self.click("booking-submit")
        return self.wait_for_any(*self.OUTCOMES)

    def confirmation(self) -> tuple[str, str]:
        return self.text("booking-success-id"), self.text("booking-success-total")

    def error(self) -> str:
        return self.text("booking-error")

    def field_is_missing(self, test_id: str) -> bool:
        """HTML5 validation state: the browser blocked the submit for this field."""
        return bool(
            self.driver.execute_script(
                "return arguments[0].validity.valueMissing", self.find(test_id)
            )
        )

    # fare change dialog
    def fare_change(self) -> tuple[str, str, str]:
        self.find("fare-change-dialog")
        return (
            self.text("fare-change-old"),
            self.text("fare-change-new"),
            self.text("fare-change-total"),
        )

    @allure.step("accept the new fare")
    def accept_new_fare(self) -> str:
        self.click("fare-change-accept")
        self.wait_gone("fare-change-dialog")
        return self.wait_for_any("booking-success", "booking-error")

    @allure.step("decline the new fare")
    def decline_new_fare(self) -> None:
        self.click("fare-change-decline")
        self.wait_gone("fare-change-dialog")

    def go_to_history(self) -> BookingsPage:
        self.click("booking-success-history")
        return BookingsPage(self.driver, self.base_url).wait_loaded()
