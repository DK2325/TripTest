"""Page objects for the agent portal. Methods describe what an agent does, not how the DOM
is built; tests read as the user journey."""

from dataclasses import dataclass
from datetime import date
from typing import Self

import allure

from tests.core.assertions import first
from tests.ui.pages.base_page import BasePage, testid, testid_with


@dataclass(frozen=True)
class ResultCard:
    item_id: str
    price_text: str
    has_day_offset: bool


class NavBar(BasePage):
    def wait_loaded(self) -> Self:
        self.find("nav-agent-name")
        return self

    def agent_name(self) -> str:
        return self.text("nav-agent-name")

    def go_to_bookings(self) -> "BookingsPage":
        self.click("nav-bookings")
        return BookingsPage(self.driver, self.base_url).wait_loaded()

    def go_to_wallet(self) -> "WalletPage":
        self.click("nav-wallet")
        return WalletPage(self.driver, self.base_url).wait_loaded()

    def go_to_search(self) -> "SearchPage":
        self.click("nav-search")
        return SearchPage(self.driver, self.base_url).wait_loaded()

    def log_out(self) -> "LoginPage":
        self.click("nav-logout")
        return LoginPage(self.driver, self.base_url).wait_loaded()


class PortalPage(BasePage):
    """Any page behind login: they all carry the navigation bar."""

    @property
    def nav(self) -> NavBar:
        return NavBar(self.driver, self.base_url)


class LoginPage(BasePage):
    path = "/login"

    def wait_loaded(self) -> Self:
        self.find("login-form")
        return self

    @allure.step("log in as {email}")
    def log_in(self, email: str, password: str) -> "SearchPage":
        self.submit(email, password)
        return SearchPage(self.driver, self.base_url).wait_loaded()

    def submit(self, email: str, password: str) -> None:
        self.fill("login-email", email)
        self.fill("login-password", password)
        self.click("login-submit")

    def error(self) -> str:
        return self.text("login-error")


class SearchPage(PortalPage):
    path = "/search"
    OUTCOMES = ("results-list", "results-empty", "results-error")

    def wait_loaded(self) -> Self:
        self.find("search-form")
        return self

    @allure.step("search flights {origin}-{destination} on {departure}")
    def search_flights(
        self,
        origin: str,
        destination: str,
        departure: date,
        adults: int = 1,
        children: int = 0,
        infants: int = 0,
    ) -> str:
        """Run a search and return the outcome: results-list, results-empty or results-error."""
        self.fill("search-origin", origin)
        self.fill("search-destination", destination)
        self.set_input("search-departure-date", departure.isoformat())
        self.fill("search-adults", adults)
        self.fill("search-children", children)
        self.fill("search-infants", infants)
        self.click("search-submit")
        return self.outcome()

    def results(self) -> list[ResultCard]:
        cards = []
        for card in self.find_all("result-card"):
            cards.append(
                ResultCard(
                    item_id=card.get_attribute("data-item-id") or "",
                    price_text=card.find_element(*testid("result-price")).text,
                    has_day_offset=bool(card.find_elements(*testid("result-day-offset"))),
                )
            )
        return cards

    def outcome(self) -> str:
        """Which search outcome is on screen: results-list, results-empty or results-error."""
        return self.wait_for_any(*self.OUTCOMES)

    def result(self, item_id: str) -> ResultCard:
        shown = self.results()
        matches = [card for card in shown if card.item_id == item_id]
        return first(
            matches,
            f"result card for {item_id} (page shows {self.outcome()}, "
            f"cards: {[c.item_id for c in shown]})",
        )

    @allure.step("select {item_id}")
    def select(self, item_id: str) -> "BookingPage":
        self.result(item_id)  # a readable failure if the search did not return it
        card = self.find(testid_with("result-card", "data-item-id", item_id))
        card.find_element(*testid("result-select")).click()
        return BookingPage(self.driver, self.base_url).wait_loaded()

    def page_info(self) -> str:
        return self.text("results-page-info")

    def next_page(self) -> None:
        top = first(self.results(), "result card on the current page").item_id
        self.click("results-next")
        self.wait().until(lambda _: self.results() and self.results()[0].item_id != top)

    def empty_message(self) -> str:
        return self.text("results-empty")

    def error(self) -> str:
        return self.text("results-error")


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

    def go_to_history(self) -> "BookingsPage":
        self.click("booking-success-history")
        return BookingsPage(self.driver, self.base_url).wait_loaded()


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
    def open_cancel(self, booking_id: str) -> "RefundDialog":
        self.click(f"booking-cancel-{booking_id}")
        return RefundDialog(self.driver, self.base_url).wait_loaded()

    def filter_status(self, status: str) -> None:
        self.choose("bookings-filter-status", status)
        self.wait_loaded()

    def notice(self) -> str:
        return self.text("bookings-notice")

    def empty_message(self) -> str:
        return self.text("bookings-empty")


class RefundDialog(BasePage):
    def wait_loaded(self) -> Self:
        self.find("refund-preview-dialog")
        return self

    def percentage(self) -> str:
        return self.text("refund-preview-percentage")

    def amount(self) -> str:
        return self.text("refund-preview-amount")

    @allure.step("confirm cancellation")
    def confirm(self) -> BookingsPage:
        self.click("refund-confirm")
        self.wait_gone("refund-preview-dialog")
        page = BookingsPage(self.driver, self.base_url)
        page.find("bookings-notice")
        return page

    @allure.step("keep the booking")
    def dismiss(self) -> BookingsPage:
        self.click("refund-dismiss")
        self.wait_gone("refund-preview-dialog")
        return BookingsPage(self.driver, self.base_url)


class WalletPage(PortalPage):
    path = "/wallet"

    def wait_loaded(self) -> Self:
        self.wait_for_any("wallet-balance", "wallet-error")
        return self

    def balance(self) -> float:
        return float(self.find("wallet-balance").get_attribute("data-amount") or "nan")

    def transaction_types(self) -> list[str]:
        return [row.text for row in self.find_all("wallet-txn-type")]
