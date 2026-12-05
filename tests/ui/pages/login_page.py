"""Login screen."""

from typing import Self

import allure

from tests.ui.pages.base_page import BasePage
from tests.ui.pages.search_page import SearchPage


class LoginPage(BasePage):
    path = "/login"

    def wait_loaded(self) -> Self:
        self.find("login-form")
        return self

    @allure.step("log in as {email}")
    def log_in(self, email: str, password: str) -> SearchPage:
        self.submit(email, password)
        return SearchPage(self.driver, self.base_url).wait_loaded()

    def submit(self, email: str, password: str) -> None:
        self.fill("login-email", email)
        self.fill("login-password", password)
        self.click("login-submit")

    def error(self) -> str:
        return self.text("login-error")
