"""Refund preview shown before a cancellation is confirmed."""

from typing import TYPE_CHECKING, Self

import allure

from tests.ui.pages.base_page import BasePage

if TYPE_CHECKING:
    from tests.ui.pages.bookings_page import BookingsPage

# The bookings page opens this dialog and the dialog returns to the bookings page, so
# BookingsPage is imported where it is used to keep the import graph acyclic.


class RefundDialog(BasePage):
    def wait_loaded(self) -> Self:
        self.find("refund-preview-dialog")
        return self

    def percentage(self) -> str:
        return self.text("refund-preview-percentage")

    def amount(self) -> str:
        return self.text("refund-preview-amount")

    @allure.step("confirm cancellation")
    def confirm(self) -> "BookingsPage":
        from tests.ui.pages.bookings_page import BookingsPage

        self.click("refund-confirm")
        self.wait_gone("refund-preview-dialog")
        page = BookingsPage(self.driver, self.base_url)
        page.find("bookings-notice")
        return page

    @allure.step("keep the booking")
    def dismiss(self) -> "BookingsPage":
        from tests.ui.pages.bookings_page import BookingsPage

        self.click("refund-dismiss")
        self.wait_gone("refund-preview-dialog")
        return BookingsPage(self.driver, self.base_url)
