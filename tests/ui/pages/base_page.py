"""Base page: every locator is a data-testid, every wait is explicit."""

from typing import Self

import allure
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.remote.webelement import WebElement
from selenium.webdriver.support import expected_conditions as ec
from selenium.webdriver.support.ui import Select, WebDriverWait

DEFAULT_TIMEOUT = 10

Locator = tuple[str, str]

# React keeps its own copy of an input's value. Setting `.value` directly is ignored, so the
# native setter is called and an input event dispatched, which React's onChange listens to.
# Used for <input type="date">, whose typed format depends on the OS locale.
SET_INPUT_VALUE_JS = """
const [element, value] = arguments;
const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
setter.call(element, value);
element.dispatchEvent(new Event('input', { bubbles: true }));
"""


def testid(value: str) -> Locator:
    return (By.CSS_SELECTOR, f'[data-testid="{value}"]')


def testid_with(value: str, attribute: str, attribute_value: str) -> Locator:
    return (By.CSS_SELECTOR, f'[data-testid="{value}"][{attribute}="{attribute_value}"]')


class BasePage:
    path = "/"

    def __init__(self, driver: WebDriver, base_url: str, timeout: float = DEFAULT_TIMEOUT):
        self.driver = driver
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout

    # ------------------------------------------------------------------ navigation
    def open(self) -> Self:
        with allure.step(f"open {self.path}"):
            self.driver.get(self.base_url + self.path)
        return self.wait_loaded()

    def wait_loaded(self) -> Self:
        """Subclasses wait for an element that proves the page rendered."""
        return self

    def wait(self, timeout: float | None = None) -> WebDriverWait:
        return WebDriverWait(self.driver, timeout or self.timeout)

    # ------------------------------------------------------------------ finding
    def find(self, locator: Locator | str, timeout: float | None = None) -> WebElement:
        locator = testid(locator) if isinstance(locator, str) else locator
        return self.wait(timeout).until(ec.visibility_of_element_located(locator))

    def find_all(self, locator: Locator | str) -> list[WebElement]:
        locator = testid(locator) if isinstance(locator, str) else locator
        return self.driver.find_elements(*locator)

    def is_visible(self, locator: Locator | str, timeout: float = 0.5) -> bool:
        try:
            self.find(locator, timeout)
            return True
        except Exception:  # TimeoutException, or the element went stale while checking
            return False

    def wait_gone(self, locator: Locator | str, timeout: float | None = None) -> None:
        locator = testid(locator) if isinstance(locator, str) else locator
        self.wait(timeout).until(ec.invisibility_of_element_located(locator))

    def wait_for_any(self, *testids: str, timeout: float | None = None) -> str:
        """Wait until one of several outcomes is visible; return which one."""

        def first_visible(driver: WebDriver) -> str | bool:
            for value in testids:
                elements = driver.find_elements(*testid(value))
                if elements and elements[0].is_displayed():
                    return value
            return False

        return self.wait(timeout).until(first_visible)

    # ------------------------------------------------------------------ acting
    def click(self, locator: Locator | str) -> None:
        locator = testid(locator) if isinstance(locator, str) else locator
        self.wait().until(ec.element_to_be_clickable(locator)).click()

    def fill(self, locator: Locator | str, value: str | int) -> None:
        """Replace the field's content. Select-all + type works for React-controlled inputs,
        where element.clear() does not fire onChange."""
        element = self.find(locator)
        element.send_keys(Keys.CONTROL, "a")
        element.send_keys(str(value))

    def set_input(self, locator: Locator | str, value: str) -> None:
        self.driver.execute_script(SET_INPUT_VALUE_JS, self.find(locator), value)

    def choose(self, locator: Locator | str, value: str) -> None:
        Select(self.find(locator)).select_by_value(value)

    def text(self, locator: Locator | str) -> str:
        return self.find(locator).text.strip()

    def wait_text(self, locator: Locator | str, expected: str) -> None:
        locator = testid(locator) if isinstance(locator, str) else locator
        self.wait().until(ec.text_to_be_present_in_element(locator, expected))
