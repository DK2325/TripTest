# Design decisions

Each entry: the decision, the alternatives, and why.

## System under test

### D1. One MySQL server, one database per service
Each service owns its schema (`booking_db`, `wallet_db`, `supplier_db`) and only reaches the
others over HTTP. A separate MySQL container per service would be truer to production but
triples memory use for no extra test value. The data-ownership rule is what matters for
testing: DB tests must verify each service's own tables, and contract tests cover the HTTP seams.

### D2. Booking order: quote → reserve → debit → confirm, with compensation
Reserving inventory before charging means a sold-out failure never touches money. If the
debit then fails (insufficient funds, wallet down) the seat is released and the pending row
deleted. The reverse order (charge first) would need refunds on every sold-out race, which
is worse for the agent and harder to reason about.

### D3. Idempotency: unique `(agent_id, idempotency_key)` + request fingerprint
The booking row is inserted as `PENDING` and committed *before* calling the supplier, so a
concurrent retry hits the unique constraint instead of racing. A retry returns the stored
booking with `200` and `Idempotent-Replayed: true`. The same key with a different body is a
client bug and returns `422 IDEMPOTENCY_KEY_REUSED` (the Stripe convention). The wallet adds
a second layer: ledger rows are unique on `(agent, type, reference)`, so even a buggy caller
cannot debit the same booking twice with the same reference.

### D4. Fare change is a 409 the client must acknowledge
The client sends `expected_unit_price` (what the agent saw). If the supplier re-prices, the
API answers `409 FARE_CHANGED` with old and new price and the new total; the portal shows a
confirmation dialog and resubmits with the new price. This keeps the server stateless (no
"held quote" table) and makes the agent's consent explicit in the request itself.

### D5. Refund policy boundaries
"100% if >72h, 50% if 24–72h, 0% if <24h" leaves exactly-72h and exactly-24h ambiguous.
Decision: both boundaries belong to the 50% band (strictly more than 72h for a full refund;
24h itself still earns 50%). This was written down before the tests so the boundary tests
have an unambiguous oracle.

### D6. IDOR returns 404, not 403
A 403 confirms the booking exists, which lets an attacker enumerate valid ids. 404 reveals nothing.

### D7. Test hooks behind `TEST_HOOKS=true`
Admin endpoints (create agent, create flight, set supplier behaviour) and the `X-Mock-Now`
clock header exist only when the flag is on. They make tests fast and independent: every
test creates its own agent and inventory instead of sharing seed data. In production the
flag is off and the routes are not even mounted.

### D8. Per-request clock (`X-Mock-Now`) instead of a global fake clock
Refund boundary tests need "exactly 72h before departure". A global clock endpoint would break
parallel runs (one worker's time travel affects another's). A header scoped to one request is
parallel-safe and needs no cleanup.

### D9. Scoped supplier failure injection
Behaviour rules are keyed by item id, route, city or `*`. A test that breaks "its" flight does
not disturb other xdist workers. `*` (global) exists for manual demos and for the JMeter
slow-supplier run, which runs alone.

### D10. Supplier responses validated on the consumer side
booking-service parses supplier JSON into pydantic models. Malformed JSON or a missing field
becomes `502 SUPPLIER_BAD_RESPONSE` rather than an unhandled 500 halfway through a booking.
Timeouts map to `504 SUPPLIER_TIMEOUT`, supplier 5xx to `502 SUPPLIER_ERROR`.

### D11. Hotel inventory is a single room count, not per night
Real hotel inventory is per date. A per-night calendar adds a lot of code and no new testing
technique, so hotels keep one `rooms_available` counter. Listed as a known limitation.

### D12. Money as `Decimal`, JSON as numbers
Arithmetic is `Decimal` with `ROUND_HALF_UP` to 2 dp; MySQL stores `DECIMAL(12,2)`. JSON
uses plain numbers because every consumer (Postman, JMeter, the portal) handles them natively.
Totals are computed on the server only, never trusted from the client.

### D13. PBKDF2 from the standard library for passwords
No extra native dependency, and fast enough at 100k iterations for a test suite that creates
an agent per test. A production system would use argon2/bcrypt with a higher work factor.

### D14. One Docker image for the three Python services
Same base, same dependencies; compose selects the app with `command`. One build, smaller
disk footprint, identical runtime for every service.

## Test framework

### D15. Clients return raw responses
API clients never raise on 4xx/5xx; they return `requests.Response`. Negative tests are half
the suite, and a client that throws would force `pytest.raises` around every one of them.
`assert_status` / `assert_error` give one-line assertions with the body in the failure message.

### D16. A fresh agent per test instead of shared seed users
Each money-moving test creates its own agent through the admin hook (~0.1 s). Balances,
ledgers and booking histories are then exact (`balance == initial - total`), and tests can
run in any order and in parallel. Seeded demo agents are used only for read-only searches.

### D17. Unique random routes for test inventory
Searches on seeded routes (DEL-BOM) see every booking any parallel test makes. Tests that
count or page results create flights on a random route such as `QXZ-KPT`, so the result set
belongs to that test alone.

### D18. `catches` marker as the link between tests and seeded bugs
`@pytest.mark.catches("BUG-04")` is copied into junit properties. `tools/bug_hunt_report.py`
reads a BUG_MODE=true run and proves which bugs were caught. The matrix in
BUG_DETECTION_MATRIX.md is generated from evidence, not maintained by hand.

### D19. Strict provider schemas, tolerant consumer schemas
Provider schemas (`supplier_*`, `wallet_*`, `booking_*`) set `additionalProperties: false`:
any new or renamed field fails the provider's own contract test and forces a conscious
contract change. Consumer schemas (`consumer_*`) list only what booking-service actually reads
and accept extra fields (tolerant reader). A provider can add fields freely, but removing or
retyping one the consumer needs breaks the build. The same consumer schemas validate the
mock JSON used by unit tests, so mocks cannot drift from the real services.

### D20. Contract testing without a Pact broker
Pact would add a broker service and a second language runtime for three services in one repo.
JSON Schema gives the same two guarantees here (provider honours what the consumer reads;
mocks match reality) with plain pytest. With independent teams and release trains, Pact's
versioned contracts and can-i-deploy checks would be worth the cost.

### D21. Races are forced with a barrier, not hoped for
The last-seat test parks every thread on a `threading.Barrier` and releases them together, so
the requests genuinely overlap on every run. Without it the threads drift apart and an
oversell bug can pass by luck, which makes a flaky test that is worse than none.

### D22. Each seeded bug is proven in isolation
A full BUG_MODE run is noisy: one bug (pagination) can make unrelated tests fail.
`tools/bug_isolation.py` switches on one bug at a time (`BUGS=BUG-xx`) and runs only the tests
marked `catches("BUG-xx")` (`pytest --bug BUG-xx`), so the detection matrix shows exactly which
test catches which bug and why.

### D23. Mocks at the network boundary, a fake for the repository
Unit tests mock `SupplierClient` and `WalletClient` with `mocker.create_autospec`, the
pytest-mock equivalent of Mockito's `@Mock`: stubbed returns, `side_effect` for failures,
`assert_called_once_with` and an attached parent mock for call order. Autospec makes a call
with the wrong signature fail, so mocks cannot drift from the real client API. The repository
is an in-memory *fake* instead (`tests/unit/fakes.py`): the logic reads back what it wrote, and
scripting every repository call would test the script rather than the logic. Client parsing
is tested separately against `httpx.MockTransport`, so timeouts, 500s and truncated JSON go
through the real response-handling code without a network.

### D24. Additive startup migrations instead of Alembic
`bookings.modification_count` arrived after databases already existed. `create_all` never alters
tables, so `booking_service/migrations.py` adds missing columns idempotently on start (inspect,
then `ALTER TABLE ... ADD COLUMN`). Existing volumes upgrade without a reset. This only handles
additive changes; renames, backfills or a team with parallel branches would need Alembic.

### D25. A date change reserves first and releases last
Order: reserve seats on the new flight, settle the fare difference, release the old seats. If
payment fails, only the new seats are released and the customer still holds the original. The
reverse order (release first) could leave the customer with no seat at all if the new flight
filled up in between. The wallet reference `{id}:MOD{n}` makes the money step idempotent, and
moving to the current flight is a no-op, so a client can safely retry the PATCH.

### D26. UI flakiness fixed at the root, not with retries
The first Selenium runs failed at random right after login: clicks on the search page did
nothing. Screenshots showed no overlay. The cause was Chrome's password-manager and
leak-detection bubble, which opens after a password form is submitted and swallows input
(the demo password is on public breach lists). Adding waits or retries would have hidden it.
The driver factory turns the password manager and leak detection off in the test profile.
Other choices for stable UI tests: explicit waits only (implicit wait is 0, since mixing the
two compounds timeouts), one browser per test, test data created through the API, and a
session injected into localStorage for every test except the login tests themselves.

### D27. Dates are set through React's value setter
`<input type="date">` accepts typed text in the OS locale's order (mm/dd/yyyy on one machine,
dd/mm/yyyy on another), so `send_keys` is not portable between developer laptops and CI. The
base page sets the value with the native `HTMLInputElement` setter and dispatches an `input`
event, which React's `onChange` receives exactly as if the user had picked the date.

### D28. Reruns only for UI tests, and always visible
`pytest-rerunfailures` runs only on the Selenium job (`--reruns 1`). A browser test can fail for
reasons outside the system (a slow CI runner, a renderer hiccup), and one retry stops those
from blocking a merge. API, DB, contract and edge tests never rerun: a flaky API test means a
race in the system or a dependency between tests, and a retry would hide exactly the bugs
(idempotency, overselling) this suite exists to find. Reruns are not silent: they appear in the
junit file and as retries in Allure, and a test that needs reruns on consecutive nights goes
to the quarantine list with an issue, rather than getting more retries.

### D29. CI in layers
- **Every push**: lint, frontend build, unit tests (no services), then smoke and contracts
  against the stack. About five minutes, so it runs on every push.
- **main, nightly and on demand**: full regression (API, DB, edge, UI, Newman) with one Allure
  report. Each suite runs even if an earlier one failed, and the final step fails the job if
  any did.
- **Manual**: performance, because shared runners give noisy numbers, and the bug hunt,
  because it starts the stack with bugs on and its test step is expected to fail. The bug
  hunt's verdict is the bug report: green only when all ten seeded bugs were caught.

### D30. AI test design: Groq, a validated schema, and drafts only
`tools/ai_testgen` calls Groq's OpenAI-compatible endpoint over plain `httpx`: one endpoint, and
the retry policy for free-tier rate limits (Retry-After, exponential back-off, 5 attempts) is
visible in the code instead of buried in an SDK. The default model is `openai/gpt-oss-120b`,
because the free plan served no Llama chat models when this was built (`--list-models` shows
what a key can use). `GROQ_MODEL` switches models without code changes. The model only designs
cases: its JSON is validated against a strict pydantic schema (one repair round-trip on
failure), and the markdown, CSV and pytest files are rendered by deterministic code, so a bad
answer cannot write arbitrary files or code. Skeletons are `pytest.skip`ped drafts in a
git-ignored folder outside `testpaths`; the committed sample carries review notes on what the
model got wrong.

## Performance

### D31. Worker processes are configurable, and the default stays at one
Each service runs `uvicorn --workers ${<SERVICE>_WORKERS:-1}`. The spike test
(PERFORMANCE_REPORT, "Spike with 1 vs 4 uvicorn workers") measured that one process per service
is the throughput limit: booking-service pinned at its single-process CPU ceiling while MySQL
idled, and four workers raised the peak from about 69 to 113 req/s. The default stays at one
anyway:
- **Failure injection is per process.** The supplier keeps behaviour rules in memory. With
  several workers a rule would reach one process and the next request could land on another,
  so a test would pass or fail at random. Moving the rules to MySQL would fix that, at the cost
  of a query on every supplier call for a test-only feature. Instead the control endpoint
  refuses every mode except `normal` when `SUPPLIER_WORKERS` > 1 (`409
  BEHAVIOUR_NEEDS_ONE_WORKER`), so the failure is loud rather than random.
- **Tests do not need it.** The functional suites run at a few requests per second, and one
  process keeps logs in order and the race tests (BUG-07) as they were designed.
- **Start-up is safe either way.** Every worker runs the start-up hook (create tables, migrate,
  seed an empty database). A MySQL named lock (`GET_LOCK`) serialises it, so the first worker
  does the work and the rest find it done; checked on an empty volume with four workers per
  service (one seed, no errors).
- **Connections.** Each process has its own pool of up to 50 connections, so four workers on
  all three services could in theory ask for 600 against MySQL's 400. A production setting
  would size pools per process (or raise the limit) before scaling workers.

Raising workers is a deployment choice, made per environment through the environment
variables, and the Performance workflow takes it as an input.

