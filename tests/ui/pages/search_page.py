"""Flight search and results."""

from dataclasses import dataclass
from datetime import date
from typing import Self

import allure

from tests.core.assertions import first
from tests.ui.pages.base_page import testid, testid_with
from tests.ui.pages.booking_page import BookingPage
from tests.ui.pages.portal_page import PortalPage


@dataclass(frozen=True)
class ResultCard:
    item_id: str
    price_text: str
    has_day_offset: bool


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
    def select(self, item_id: str) -> BookingPage:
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
