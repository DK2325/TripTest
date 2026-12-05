"""Booking history: status, refunds and cancellation."""

from typing import Self

import allure

from tests.ui.pages.change_date_page import ChangeDatePage
from tests.ui.pages.portal_page import PortalPage
from tests.ui.pages.refund_dialog import RefundDialog


class BookingsPage(PortalPage):
    path = "/bookings"

    def wait_loaded(self) -> Self:
        self.wait_for_any("bookings-table", "bookings-empty", "bookings-error")
        return self

    def status(self, booking_id: str) -> str:
        return self.text(f"booking-status-{booking_id}")

    def refund_text(self, booking_id: str) -> str:
        return self.text(f"booking-refund-{booking_id}")

    def has_row(self, booking_id: str) -> bool:
        return self.is_visible(f"booking-row-{booking_id}")

    def can_cancel(self, booking_id: str) -> bool:
        return self.is_visible(f"booking-cancel-{booking_id}")

    @allure.step("open cancellation for {booking_id}")
    def open_cancel(self, booking_id: str) -> RefundDialog:
        self.click(f"booking-cancel-{booking_id}")
        return RefundDialog(self.driver, self.base_url).wait_loaded()

    def travel_date(self, booking_id: str) -> str:
        return self.text(f"booking-date-{booking_id}")

    def can_change_date(self, booking_id: str) -> bool:
        return self.is_visible(f"booking-change-date-{booking_id}")

    @allure.step("open date change for {booking_id}")
    def open_change_date(self, booking_id: str) -> ChangeDatePage:
        self.click(f"booking-change-date-{booking_id}")
        return ChangeDatePage(self.driver, self.base_url, booking_id).wait_loaded()

    def filter_status(self, status: str) -> None:
        self.choose("bookings-filter-status", status)
        self.wait_loaded()

    def notice(self) -> str:
        return self.text("bookings-notice")

    def empty_message(self) -> str:
        return self.text("bookings-empty")
