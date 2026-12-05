"""Base for every page behind login."""

from tests.ui.pages.base_page import BasePage
from tests.ui.pages.nav_bar import NavBar


class PortalPage(BasePage):
    """Any page behind login: they all carry the navigation bar."""

    @property
    def nav(self) -> NavBar:
        return NavBar(self.driver, self.base_url)
