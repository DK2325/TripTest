"""Capture the README screenshots into docs/screenshots/.

    python tools/capture_screenshots.py            # portal + reports
    python tools/capture_screenshots.py portal     # only the agent portal
    python tools/capture_screenshots.py reports    # only Allure, Newman and JMeter

Portal shots drive the running stack (clean build) as the seeded demo agent, through the
same page objects the UI suite uses; they leave one demo booking behind, so run `make seed`
afterwards. Report shots need the outputs of earlier runs (paths in REPORTS) and the Allure
CLI on PATH; a missing report is skipped with a note, not an error.
"""

import contextlib
import functools
import http.server
import json
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path

from selenium.webdriver.remote.webdriver import WebDriver
from selenium.webdriver.support.ui import WebDriverWait

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests.core.clients import BookingClient, SupplierClient  # noqa: E402
from tests.core.config import load_config  # noqa: E402
from tests.core.timeutil import ist_today  # noqa: E402
from tests.data.factories import flight_booking  # noqa: E402
from tests.ui.driver import create_driver  # noqa: E402
from tests.ui.pages import LoginPage, SearchPage  # noqa: E402

OUT = ROOT / "docs" / "screenshots"
WINDOW = (1440, 900)
DEMO_EMAIL, DEMO_PASSWORD = "riya@skyways.example.com", "Travel@123"
ROUTE = ("DEL", "DXB")  # seeded: a red-eye (+1 day) and a morning flight every day
TRAVEL_DAY = ist_today() + timedelta(days=10)
ALLURE_CLEAN = ROOT / "reports" / "allure-clean"  # pytest --alluredir on the clean build
ALLURE_BUGS = ROOT / "reports" / "allure-bug"  # the same on BUG_MODE=true
BUG_EXAMPLE = "test_arrival_local_date_and_day_offset[DEL-DXB-red-eye]"
NEWMAN = ROOT / "postman" / "newman" / "report.html"
JMETER = ROOT / "performance" / "results" / "spike" / "dashboard" / "index.html"


def shot(driver: WebDriver, name: str) -> None:
    path = OUT / f"{name}.png"
    driver.save_screenshot(str(path))
    print(f"wrote {path.relative_to(ROOT)}")


# ------------------------------------------------------------------------------ portal
def portal(driver: WebDriver) -> None:
    config = load_config()
    api = BookingClient(config.booking_url, admin_token=config.admin_token)
    supplier = SupplierClient(config.supplier_url, config.supplier_api_key)
    client = api.as_agent(api.login(DEMO_EMAIL, DEMO_PASSWORD).json()["access_token"])
    origin, destination = ROUTE
    flights = client.search_flights(
        origin=origin, destination=destination, departure_date=TRAVEL_DAY.isoformat()
    ).json()["items"]
    red_eye = next(f for f in flights if f["arrival_day_offset"] == 1)
    morning = next(f for f in flights if f["arrival_day_offset"] == 0)

    login = LoginPage(driver, config.frontend_url).open()
    search = login.log_in(DEMO_EMAIL, DEMO_PASSWORD)
    search.search_flights(origin, destination, TRAVEL_DAY)
    shot(driver, "portal-search-results")

    supplier.set_behaviour("price_changed", morning["id"])
    try:
        booking = search.select(morning["id"])
        booking.fill_passenger(0, "Asha", "Verma", TRAVEL_DAY.replace(year=1990), "P1234567")
        booking.confirm()
        booking.fare_change()
        shot(driver, "portal-fare-change")
        booking.decline_new_fare()
    finally:
        supplier.set_behaviour("normal", morning["id"])

    trip = client.create_booking(flight_booking(red_eye)).json()
    bookings = SearchPage(driver, config.frontend_url).nav.go_to_bookings()
    bookings.open_cancel(trip["id"])
    shot(driver, "portal-bookings-refund")
    driver.refresh()

    later = TRAVEL_DAY + timedelta(days=3)
    options = client.search_flights(
        origin=origin, destination=destination, departure_date=later.isoformat()
    ).json()["items"]
    change = bookings.wait_loaded().open_change_date(trip["id"])
    change.search(later)
    change.choose(next(f for f in options if f["price"] != red_eye["price"])["id"])
    shot(driver, "portal-change-date")  # previewed, not confirmed

    change.nav.go_to_wallet()
    shot(driver, "portal-wallet")


# ------------------------------------------------------------------------------ reports
@contextlib.contextmanager
def serve(directory: Path) -> Iterator[str]:
    """Serve a report folder over HTTP (Allure cannot load its data from file://)."""
    handler = functools.partial(QuietHandler, directory=str(directory))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass


def allure_html(results: Path) -> Path:
    html = results.with_name(results.name + "-html")
    allure = "allure.cmd" if sys.platform == "win32" else "allure"
    subprocess.run([allure, "generate", str(results), "-o", str(html), "--clean"], check=True)
    return html


def wait_for(driver: WebDriver, css: str, timeout: float = 20) -> None:
    WebDriverWait(driver, timeout).until(
        lambda d: d.execute_script(f"return !!document.querySelector({json.dumps(css)})")
    )


def test_uid(html: Path, name: str) -> str:
    for case in (html / "data" / "test-cases").glob("*.json"):
        data = json.loads(case.read_text(encoding="utf-8"))
        if data["name"] == name:
            return data["uid"]
    raise LookupError(f"{name} not in {html}")


def allure_overview(driver: WebDriver) -> None:
    with serve(allure_html(ALLURE_CLEAN)) as url:
        driver.get(f"{url}/index.html")
        wait_for(driver, ".widget__body .chart__svg, .summary-widget__chart")
        wait_for(driver, ".widget[data-id='suites'] .table__row")
        shot(driver, "allure-overview")


def allure_bug_failure(driver: WebDriver) -> None:
    html = allure_html(ALLURE_BUGS)
    with serve(html) as url:
        driver.get(f"{url}/index.html#testresult/{test_uid(html, BUG_EXAMPLE)}")
        wait_for(driver, ".test-result__status-details, .status-details")
        shot(driver, "allure-bug-failure")


def static_page(path: Path, name: str, ready_css: str) -> Callable[[WebDriver], None]:
    def capture(driver: WebDriver) -> None:
        with serve(path.parent) as url:
            driver.get(f"{url}/{path.name}")
            wait_for(driver, ready_css)
            shot(driver, name)

    return capture


def reports(driver: WebDriver) -> None:
    steps: list[tuple[Path, Callable[[WebDriver], None]]] = [
        (ALLURE_CLEAN, allure_overview),
        (ALLURE_BUGS, allure_bug_failure),
        (NEWMAN, static_page(NEWMAN, "newman-report", "body .card, body table")),
        (JMETER, static_page(JMETER, "jmeter-dashboard", "#apdexTable, #statisticsTable")),
    ]
    for source, capture in steps:
        if not source.exists():
            print(f"skipped {capture.__name__}: {source.relative_to(ROOT)} not found")
            continue
        capture(driver)


def main(args: list[str]) -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    wanted = set(args) or {"portal", "reports"}
    driver = create_driver(headless=True)
    driver.set_window_size(*WINDOW)
    try:
        if "portal" in wanted:
            portal(driver)
        if "reports" in wanted:
            reports(driver)
    finally:
        driver.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
