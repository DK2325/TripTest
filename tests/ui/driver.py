"""Chrome driver factory.

Selenium Manager (bundled with Selenium 4.6+) downloads a chromedriver that matches the
installed Chrome, so there is no driver binary to keep in sync.
"""

from selenium import webdriver
from selenium.webdriver.chrome.webdriver import WebDriver

WINDOW_SIZE = "1400,1000"


def chrome_options(headless: bool) -> webdriver.ChromeOptions:
    options = webdriver.ChromeOptions()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument(f"--window-size={WINDOW_SIZE}")
    # CI containers: /dev/shm is tiny and there is no user namespace sandbox.
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--no-sandbox")
    # Chrome's password-manager and leak-detection bubbles appear after a login form is
    # submitted and swallow the next clicks. They made the first UI runs flaky
    # (docs/DECISIONS.md D26), so the test profile switches them off entirely.
    options.add_experimental_option(
        "prefs",
        {
            "credentials_enable_service": False,
            "profile.password_manager_enabled": False,
            "profile.password_manager_leak_detection": False,
        },
    )
    options.add_argument("--disable-features=PasswordLeakDetection")
    options.set_capability("goog:loggingPrefs", {"browser": "ALL"})
    return options


def create_driver(headless: bool) -> WebDriver:
    driver = webdriver.Chrome(options=chrome_options(headless))
    driver.implicitly_wait(0)  # explicit waits only: implicit + explicit waits compound
    return driver
