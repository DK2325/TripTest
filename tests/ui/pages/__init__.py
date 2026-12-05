"""Page objects for the agent portal, one module per page.

Methods describe what an agent does, not how the DOM is built, so tests read as the user's
journey. Import pages from here: `from tests.ui.pages import LoginPage, SearchPage`.
"""

from tests.ui.pages.base_page import BasePage
from tests.ui.pages.booking_page import BookingPage
from tests.ui.pages.bookings_page import BookingsPage
from tests.ui.pages.change_date_page import ChangeDatePage, ChangeResult, FarePreview
from tests.ui.pages.login_page import LoginPage
from tests.ui.pages.nav_bar import NavBar
from tests.ui.pages.portal_page import PortalPage
from tests.ui.pages.refund_dialog import RefundDialog
from tests.ui.pages.search_page import ResultCard, SearchPage
from tests.ui.pages.wallet_page import WalletPage

__all__ = [
    "BasePage",
    "BookingPage",
    "BookingsPage",
    "ChangeDatePage",
    "ChangeResult",
    "FarePreview",
    "LoginPage",
    "NavBar",
    "PortalPage",
    "RefundDialog",
    "ResultCard",
    "SearchPage",
    "WalletPage",
]
