"""The navigation bar shown on every page behind login."""

from typing import TYPE_CHECKING, Self

from tests.ui.pages.base_page import BasePage

if TYPE_CHECKING:
    from tests.ui.pages.bookings_page import BookingsPage
    from tests.ui.pages.login_page import LoginPage
    from tests.ui.pages.search_page import SearchPage
    from tests.ui.pages.wallet_page import WalletPage

# Every page carries the nav bar and the nav bar leads to every page, so the target pages are
# imported where they are used, not at module level, to keep the import graph acyclic.


class NavBar(BasePage):
    def wait_loaded(self) -> Self:
        self.find("nav-agent-name")
        return self

    def agent_name(self) -> str:
        return self.text("nav-agent-name")

    def go_to_bookings(self) -> "BookingsPage":
        from tests.ui.pages.bookings_page import BookingsPage

        self.click("nav-bookings")
        return BookingsPage(self.driver, self.base_url).wait_loaded()

    def go_to_wallet(self) -> "WalletPage":
        from tests.ui.pages.wallet_page import WalletPage

        self.click("nav-wallet")
        return WalletPage(self.driver, self.base_url).wait_loaded()

    def go_to_search(self) -> "SearchPage":
        from tests.ui.pages.search_page import SearchPage

        self.click("nav-search")
        return SearchPage(self.driver, self.base_url).wait_loaded()

    def log_out(self) -> "LoginPage":
        from tests.ui.pages.login_page import LoginPage

        self.click("nav-logout")
        return LoginPage(self.driver, self.base_url).wait_loaded()
