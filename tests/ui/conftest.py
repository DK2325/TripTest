"""Selenium fixtures.

- One browser per test: tests stay independent and parallel-safe under xdist.
- Test data (agents, flights, bookings) is created through the API, not the UI: faster, and
  a UI test then fails only for UI reasons.
- On failure: screenshot, page source and browser console are saved to reports/ui/ and
  attached to the Allure report.
"""

import json
import re
from collections.abc import Callable, Iterator
from pathlib import Path

import allure
import pytest
import requests
from selenium.webdriver.remote.webdriver import WebDriver

from tests.core.actors import Agent
from tests.core.assertions import assert_status
from tests.core.config import TestConfig
from tests.ui.driver import create_driver
from tests.ui.pages.pages import LoginPage, SearchPage

ARTIFACT_DIR = Path(__file__).resolve().parents[2] / "reports" / "ui"


@pytest.fixture(scope="session")
def frontend_url(config: TestConfig) -> str:
    try:
        requests.get(config.frontend_url, timeout=5).raise_for_status()
    except requests.RequestException as exc:
        pytest.exit(f"Frontend not reachable at {config.frontend_url} ({exc}). Run `make up`.")
    return config.frontend_url


@pytest.fixture
def driver(config: TestConfig, frontend_url: str) -> Iterator[WebDriver]:
    browser = create_driver(config.headless)
    yield browser
    browser.quit()


@pytest.fixture
def login_page(driver: WebDriver, frontend_url: str) -> LoginPage:
    return LoginPage(driver, frontend_url).open()


@pytest.fixture
def signed_in(driver: WebDriver, frontend_url: str) -> Callable[[Agent], SearchPage]:
    """Start a UI session for an API-created agent without typing into the login form.

    The login form has its own tests; every other test skips it by writing the same session
    the app writes after a successful login (token + agent profile in localStorage).
    """

    def start(agent: Agent) -> SearchPage:
        profile = assert_status(agent.client.me(), 200)
        LoginPage(driver, frontend_url).open()
        driver.execute_script(
            "localStorage.setItem('triptest.token', arguments[0]);"
            "localStorage.setItem('triptest.agent', arguments[1]);",
            agent.token,
            json.dumps(profile),
        )
        return SearchPage(driver, frontend_url).open()

    return start


# --------------------------------------------------------------------------- failure artifacts


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]):
    outcome = yield
    report = outcome.get_result()
    if report.when in ("setup", "call") and report.failed:
        browser = item.funcargs.get("driver") if hasattr(item, "funcargs") else None
        if browser is not None:
            save_artifacts(browser, item.nodeid)


def save_artifacts(browser: WebDriver, nodeid: str) -> None:
    ARTIFACT_DIR.mkdir(parents=True, exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_.-]+", "_", nodeid.split("::", 1)[-1])[:120]
    try:
        png = browser.get_screenshot_as_png()
        html = browser.page_source
        console = "\n".join(
            f"{entry['level']} {entry['message']}" for entry in browser.get_log("browser")
        )
    except Exception as exc:  # the browser itself may be what failed
        allure.attach(str(exc), "artifact capture failed", allure.attachment_type.TEXT)
        return
    (ARTIFACT_DIR / f"{stem}.png").write_bytes(png)
    (ARTIFACT_DIR / f"{stem}.html").write_text(html, encoding="utf-8")
    (ARTIFACT_DIR / f"{stem}.console.log").write_text(console, encoding="utf-8")
    allure.attach(png, "screenshot", allure.attachment_type.PNG)
    allure.attach(html, "page source", allure.attachment_type.HTML)
    allure.attach(console or "(empty)", "browser console", allure.attachment_type.TEXT)
    allure.attach(browser.current_url, "url", allure.attachment_type.URI_LIST)
