# tests — the automation framework

```
core/       config.py (TEST_ENV -> config/<env>.env), clients/ (one API client per service),
            db.py (MySQL helper), schema.py (JSON-schema asserts), assertions.py, logger.py,
            actors.py (Agent / BookedTrip handed out by fixtures), timeutil.py
data/       factories.py (Faker en_IN payloads), mock_data.py + mock_json/ (canned payloads)
config/     local.env, ci.env
api/        endpoint tests, positive + negative, smoke suite
db/         MySQL row verification after API actions
edge/       failure injection, idempotency, refund boundaries, races, IDOR, time zones
contract/   JSON schemas for every service response + provider/consumer checks
unit/       booking logic with supplier and wallet clients mocked (pytest-mock)
ui/         Selenium: pages/ (Page Object Model), E2E and UI negative tests
conftest.py fixtures: clients, db, agent_factory/agent, flight_factory, hotel_factory,
            booked_flight, supplier_behaviour (auto-reset), demo_agent_client
```

## Running

```bash
make up                                   # services must be running (except unit tests)
python -m pytest -m smoke -n auto         # < 30 s
python -m pytest -m "not ui" -n auto      # full API/DB/edge/contract/unit regression
python -m pytest -m ui                    # Selenium (HEADLESS=false to watch)
python -m pytest -m unit                  # no services needed
TEST_ENV=ci python -m pytest ...          # use config/ci.env
python -m pytest --alluredir reports/allure-results && allure serve reports/allure-results
```

## Markers
`smoke`, `regression`, `sprint`, `api`, `ui`, `db`, `contract`, `negative`, `unit`, `edge`,
and `catches("BUG-xx")` for tests aimed at a seeded bug (`--strict-markers` is on).

## Rules the suite follows
- **Independent and parallel-safe.** Every money-moving test gets its own agent with a known
  balance; inventory-sensitive tests create their own flight on a unique random route.
- **No sleeps.** Time-dependent rules use the `X-Mock-Now` header; UI uses explicit waits.
- **Failure output is self-explaining.** `assert_status` prints method, URL and body; every
  HTTP call is an Allure step with request/response attachments.
- **Empty results fail as checks, not crashes.** Take the first item with `first(items, what)`
  and DB rows with `present(row, what)` (`core/assertions.py`), never `items[0]` or `row[...]`
  directly: an empty list then reads "expected at least 1 flight for DEL-DXB on ..., got 0"
  and Allure files it as a product defect, not a broken test.

## Unit tests (`unit/`)
Booking logic is tested without services: supplier and wallet clients are
`mocker.create_autospec` mocks (call order and arguments matter), the repository is an
in-memory fake (`unit/fakes.py`), and HTTP clients are tested through `httpx.MockTransport`
with real error payloads, timeouts and truncated JSON. An autouse fixture forces
`BUG_MODE=false`, so unit results never depend on the environment.

## UI tests (`ui/`)
- `driver.py`: Chrome factory (headless via `HEADLESS`, password manager and leak detection off,
  browser console captured).
- `pages/`: one module per page object (`login_page`, `search_page`, `booking_page`,
  `bookings_page`, `refund_dialog`, `change_date_page`, `wallet_page`) on top of `base_page` and `portal_page`
  (pages behind login, with the `nav_bar`). Locators are `data-testid` only, waits are
  explicit, and methods return the next page or plain data. Import from the package:
  `from tests.ui.pages import SearchPage`.
- Tests create their data through the API and inject the session into localStorage, so only the
  login tests go through the login form.
- On failure: screenshot, page source and browser console go to `reports/ui/` and Allure.
- One rerun for UI tests only (`--reruns 1 -m ui`); API tests never rerun (DECISIONS D28).

## Bug hunt
```bash
make up-bugs && make test-bughunt     # expected to fail; reports/bug_hunt.md must say 10/10
pytest --bug BUG-03                   # only the tests that target one bug
python tools/bug_isolation.py         # each bug alone, then restore the clean build
```
