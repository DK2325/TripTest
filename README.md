# TripTest

[![CI](https://github.com/DK2325/TripTest/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/DK2325/TripTest/actions/workflows/ci.yml)
[![Regression](https://github.com/DK2325/TripTest/actions/workflows/regression.yml/badge.svg?branch=main)](https://github.com/DK2325/TripTest/actions/workflows/regression.yml)
[![Bug hunt](https://github.com/DK2325/TripTest/actions/workflows/bug-hunt.yml/badge.svg)](https://github.com/DK2325/TripTest/actions/workflows/bug-hunt.yml)

*Bug hunt runs the suite against the build with all ten seeded bugs on; it passes only when every bug is caught.*

A B2B travel-booking platform built to be tested, and the test-automation framework that tests
it. Travel agents search flights and hotels, book from a prepaid wallet, cancel for a
policy-based refund and change travel dates. Three microservices, a React portal and MySQL
form the system under test. **The framework is the product**: 519 pytest tests across six
layers, a Selenium page-object suite, a Postman/Newman collection, JMeter scenarios, CI
pipelines, and ten seeded bugs that the suite has to find.

```mermaid
flowchart LR
    subgraph Tests
        PY[pytest<br/>unit · contract · API · edge · DB]
        SE[Selenium POM]
        PM[Postman / Newman]
        JM[JMeter]
    end
    UI[Agent portal<br/>React · :3000] -->|/api| BS
    PY & PM & JM --> BS
    SE --> UI
    BS[booking-service<br/>:8001<br/>auth · search · bookings] -->|quote · reserve · release| SS[supplier-service<br/>:8003<br/>mock supplier + fault control]
    BS -->|debit · refund · ledger| WS[wallet-service<br/>:8002]
    BS --> DB1[(booking_db)]
    WS --> DB2[(wallet_db)]
    SS --> DB3[(supplier_db)]
    PY -. verify rows .-> DB1 & DB2 & DB3
    PY -. inject slow / 500 / bad JSON / price change .-> SS
```

## Run it in three commands

Requires Docker, Python 3.12 and (for Selenium) Chrome. Create the virtualenv once
(`python -m venv .venv`) and activate it in every new terminal.

```bash
docker compose up -d --build --wait            # MySQL, 3 services, portal on http://localhost:3000
pip install -r requirements-dev.txt            # inside the activated .venv
python -m pytest -n auto                       # all 519 tests, ~1.5 min
```

Locally the 23 UI tests open visible Chrome windows (`tests/config/local.env` has
`HEADLESS=false`); an environment variable overrides it: `HEADLESS=true` in bash,
`$env:HEADLESS = "true"` in PowerShell, or `make test-ui HEADLESS=true`. CI always runs headless.
Demo login: `riya@skyways.example.com` / `Travel@123`.

### Windows

**PowerShell**
```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1     # once per terminal; if blocked: Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
docker compose up -d --build --wait
pip install -r requirements-dev.txt
python -m pytest -n auto
$env:BUG_MODE = "true"; docker compose up -d --wait; Remove-Item Env:BUG_MODE   # bug build without make
```

**Git Bash**
```bash
python -m venv .venv
source .venv/Scripts/activate    # note: Scripts, not bin
docker compose up -d --build --wait && pip install -r requirements-dev.txt && python -m pytest -n auto
```

### make targets

`make help` lists them all. The Makefile works from bash, Git Bash, PowerShell and cmd: GNU
make on Windows comes from `winget install ezwinports.make` (or MinGW's `mingw32-make`).
Pass options as make arguments rather than shell variables, so they work in every shell:

```bash
make up                           # clean build          make up-bugs            # all ten bugs on
make up-bugs BUGS=BUG-03          # one bug              make test-bughunt       # expect 10/10 caught
make test-ui HEADLESS=false       # watch the browser    make newman  /  make perf-load
```

Without make, each target is one plain command in the `Makefile`.

## Results

| Suite | Tool | Tests | Clean build | Bug build (`BUG_MODE=true`) |
|---|---|---|---|---|
| Unit | pytest + pytest-mock | 153 | all passed | 0 failed: bugs forced off by design |
| Contract | jsonschema | 72 | all passed | 0 failed: bugs change behaviour, not shape |
| API | pytest + requests | 188 | all passed | 22 failed |
| Edge | pytest, thread barriers, `X-Mock-Now` | 74 | all passed | 29 failed |
| DB | PyMySQL | 9 | all passed | 3 failed (collateral) |
| **pytest without UI** | | **496** | **496 passed in 25 s** | **54 failed, 442 passed: 10/10 bugs caught** |
| UI | Selenium, POM, headless | 23 | 23 passed in 47 s | 11 failed |
| Postman | Newman + htmlextra | 37 requests, 125 assertions; CSV run 9 rows, 67 assertions | 0 failed | - |
| Performance | JMeter | load, spike, soak, slow supplier | SLAs met, 0% errors | - |

- **Seeded bugs caught: 10/10** with all bugs on, and **10/10 again with each bug switched on
  alone** (`tools/bug_isolation.py`). See [BUG_DETECTION_MATRIX](docs/BUG_DETECTION_MATRIX.md).
- **Performance** (one laptop): 33.5 req/s at p95 56 ms with 20 agents; saturates at about
  75 req/s in a spike and recovers within 15 s. Sampling CPU confirmed the cause, one Python
  process per service: with 4 uvicorn workers the same spike runs at 113 req/s, p50 30 ms.
  Flat p95 over a 10-minute soak; +2 s per booking when the supplier is 1 s slower. See [PERFORMANCE_REPORT](docs/PERFORMANCE_REPORT.md).

## Screenshots

**Agent portal**

| | |
|---|---|
| ![Search results](docs/screenshots/portal-search-results.png) Search: the red-eye lands next day, so it carries a **+1** badge | ![Fare change](docs/screenshots/portal-fare-change.png) The supplier re-priced at booking time: the agent must accept or decline |
| ![Refund preview](docs/screenshots/portal-bookings-refund.png) Cancellation shows the refund the policy gives before anything happens | ![Wallet](docs/screenshots/portal-wallet.png) Wallet balance and ledger: every booking is one DEBIT |
| ![Change travel date](docs/screenshots/portal-change-date.png) Changing the travel date shows the fare difference (charge or refund) before confirming | |

**Reports**

| | |
|---|---|
| ![Allure overview](docs/screenshots/allure-overview.png) Allure, clean build: 519 tests, 100% | ![Allure bug-mode failure](docs/screenshots/allure-bug-failure.png) Allure, bug build: a failure filed as a product defect, tagged with the bug it caught |
| ![Newman](docs/screenshots/newman-report.png) Newman htmlextra: 37 requests, 125 assertions, 0 failed | ![JMeter](docs/screenshots/jmeter-dashboard.png) JMeter dashboard of the spike run: 0% errors |

Recapture with `python tools/capture_screenshots.py` (needs the stack running and earlier
Allure, Newman and JMeter outputs; run `make seed` afterwards).

## What is in the repository

| Folder | What |
|---|---|
| [`services/`](services/README.md) | booking, wallet and supplier services (FastAPI, SQLAlchemy), shared `common` package with the bug flags |
| [`frontend/`](frontend/README.md) | React agent portal with `data-testid`s and loading, empty and error states |
| [`db/`](db/README.md) | MySQL init: one database per service |
| [`tests/`](tests/README.md) | the pytest framework: `core/` clients and helpers, `data/` factories, suites by layer, `ui/` page objects |
| [`postman/`](postman/README.md) | collection generated from Python, environments, CSV data, Newman scripts |
| [`performance/`](performance/README.md) | JMeter plan, scenario runner with SLA gates, timeline analysis |
| [`tools/`](tools/README.md) | `ai_testgen` (acceptance criteria to test cases via Groq), bug-hunt and isolation runners, OpenAPI export |
| [`docs/`](docs/README.md) | test plan, decisions, seeded bugs, matrix, bug reports, performance report, interview prep |
| `.github/workflows/` | push checks, regression (main and nightly), manual performance, manual bug hunt |

## Highlights

- **Proves its tests find bugs.** `BUG_MODE=true` switches on ten realistic defects (double
  charge on retry, IDOR, oversold last seat, refund boundary off-by-one, red-eye arrival date
  and more). Tests carry `@pytest.mark.catches("BUG-xx")`; the bug-hunt report fails unless
  every bug is caught.
- **Time and failures on demand.** `X-Mock-Now` moves the clock per request (refund
  boundaries tested to the second, in parallel); the mock supplier turns slow, returns 500,
  malformed JSON, sold out or a new price, for one item or route.
- **Races tested properly.** `threading.Barrier` releases concurrent bookings together, so
  the oversell and duplicate-retry tests fail every time on a buggy build instead of by luck.
- **TDD you can see in `git log`**: acceptance criteria, then red, green and refactor commits
  for the travel-date change, which the portal exposes from booking history with the fare
  difference shown before the agent confirms.
- **A UI suite that does not flake**: root-caused a password-manager bubble instead of adding
  retries (D26); one rerun, UI only, with the policy written down (D28).
- **AI with a human in the loop.** `tools/ai_testgen` turns acceptance criteria and OpenAPI
  into a case table and pytest drafts; output is schema-validated, rendered by plain code,
  and the committed sample is reviewed for what the model got wrong.

## How this maps to the SDET role

| Requirement | Where |
|---|---|
| Test strategy, test plans, test case design | [TEST_PLAN](docs/TEST_PLAN.md) (risk-based), boundary and state-transition cases in `tests/edge`, AC docs in `docs/acceptance` |
| API testing, positive and negative | `tests/api` (188 tests), `tests/edge`, Postman collection |
| Automation framework from scratch (Python, pytest) | `tests/core`, fixtures and markers, xdist, Allure, typed config per environment |
| UI automation (Selenium, POM) | `tests/ui`: page objects, explicit waits, headless, failure screenshots and page source; every outcome cross-checked against the API |
| Unit tests with mocking (Mockito-style) | `tests/unit`: `create_autospec` mocks, in-memory fake, `httpx.MockTransport` |
| TDD | travel-date change: AC, then red, green and refactor commits |
| SQL and data validation | `tests/db`, MySQL ledger and precision checks |
| Microservices, contracts | three services, JSON-schema provider and consumer contracts, failure injection |
| Postman / Newman | `postman/`: chaining, pre-request scripts, data-driven CSV, htmlextra |
| Performance (JMeter) | `performance/`, [PERFORMANCE_REPORT](docs/PERFORMANCE_REPORT.md) with p90/p95, throughput, error rate |
| CI/CD | `.github/workflows`: layered gates, nightly regression, artifacts, manual perf and bug hunt |
| Bug reporting | [BUG_REPORTS](docs/BUG_REPORTS/README.md) with real evidence and request ids |
| AI-assisted testing | `tools/ai_testgen` on Groq, with a reviewed sample |
| Security awareness | IDOR and token tests (`tests/edge/test_access_control.py`), idempotency-key abuse (`tests/edge/test_idempotency.py`) |

Design decisions and their trade-offs are recorded in [DECISIONS.md](docs/DECISIONS.md).
