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
