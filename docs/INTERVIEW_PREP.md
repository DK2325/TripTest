# Interview prep: 25 questions with model answers

Answers point at real code in this repository, so each one can be backed up by opening a file.

## Framework and design

**1. Walk me through your framework's structure.**
`tests/core` holds what tests use but never assert in: typed config per environment
(`TEST_ENV` picks `tests/config/<env>.env`), API clients that log and attach every request
and response to Allure, a DB helper, schema validation and custom assertions. `tests/data`
has factories (Faker `en_IN`) and contract-validated mock JSON. Suites sit by layer: `unit`,
`contract`, `api`, `edge`, `db`, `ui`. Fixtures in `tests/conftest.py` create an isolated agent
and inventory per test. Markers (`smoke`, `regression`, `api`, `ui`, `negative`, `edge`,
`catches("BUG-xx")`...) select suites, and `--strict-markers` stops typos.

**2. How do you keep tests independent and parallel-safe?**
Every test makes its own agent through `POST /admin/agents` with a known balance and its own
flights on a random route that no other test or seed data uses. Assertions are therefore exact
("balance is 100000 - 6500") and xdist can run them in any order. Nothing is shared except
read-only seed data. The suite runs on a dirty database, and runs twice in a row give the same
result.

**3. How do you test time-dependent rules like "100% refund if more than 72 hours away"?**
With the `X-Mock-Now` header, a per-request clock override that only exists when
`TEST_HOOKS=true`. Tests compute the instant exactly (departure minus 72 h, minus 72 h + 1 s),
so a boundary is tested to the second. Because it is per request rather than a global clock,
parallel tests cannot affect each other. D7 and D8 in `DECISIONS.md` explain why there is no
freezegun or shared fake clock.

**4. Why is there a `catches` marker?**
It links a test to the seeded bug it is meant to catch. The marker goes into the junit file;
`tools/bug_hunt_report.py` reads it after a `BUG_MODE=true` run and fails unless all ten bugs
were caught. `pytest --bug BUG-03` runs only the tests for one bug, and
`tools/bug_isolation.py` switches each bug on alone to prove its tests catch it in isolation.
It answers "how do you know your tests find bugs?" with evidence instead of coverage numbers.

**5. What did you mock, what did you fake, and why the difference?**
In unit tests, the supplier and wallet clients are `mocker.create_autospec` mocks (the pytest
equivalent of Mockito's `@Mock`). There I care about the calls themselves: quote, then
reserve, then debit, and no debit after a failed reserve. Autospec also fails on a wrong
signature. The repository is an in-memory fake, because the logic reads back what it wrote;
scripting that with return values would test the script. HTTP parsing is tested with
`httpx.MockTransport`, so truncated JSON and timeouts go through the real client code.

## API and backend

**6. How do you test idempotency?**
Three ways. (1) The same key twice: the second call returns 200 with `Idempotent-Replayed:
true`, the same id, and exactly one DEBIT in the ledger. (2) Five threads sending the same key
at once: exactly one 201, and the rest are 200 or 409 (still in progress), never a second
booking. (3) The same key with a different body: 422 `IDEMPOTENCY_KEY_REUSED`. A failed
attempt (402) must not burn the key, so a retry after a top-up succeeds. All of this lives in
`tests/edge/test_idempotency.py`, and BUG-01 is caught by all three.

**7. How did you test the "last seat" race?**
I create a flight with one seat and six agents, and use `threading.Barrier(6)` so every thread
fires its POST at the same moment. I assert exactly one 201 and five 409 `SOLD_OUT`, zero seats
left, and only one wallet charged. Without the barrier the threads drift apart and the race may
not happen, which gives a test that passes by luck. With BUG-07 on (read, sleep, write) it fails
every time.

**8. What is a contract test here, without Pact?**
JSON Schemas (Draft 2020-12, linked through a `referencing` registry). Provider schemas are
strict (`additionalProperties: false`), so an unannounced field fails. Consumer schemas list only
what booking-service reads from supplier and wallet (tolerant reader), so adding fields is
fine but removing or retyping one breaks the build. The same consumer schemas validate the
mock JSON used by unit tests, so mocks cannot drift. Meta-tests prove the schemas reject
breaking changes. With independent teams I would move to Pact for `can-i-deploy` (D20).

**9. How do you verify data, not just responses?**
`tests/db` reads MySQL directly. It checks that the ledger has one DEBIT per booking with the
right reference, that money is stored as `DECIMAL(12,2)` with no float drift, that timestamps
are UTC with microsecond precision (which caught a real newest-first ordering bug), and that
a failed booking leaves no orphan rows. The API can claim anything; the database is what
finance reconciles against.

**10. How do you test a dependency that fails?**
The mock supplier has a control endpoint (`/control/behaviour`): `slow`, `error_500`,
`malformed_json`, `sold_out` or `price_changed`, scoped to one item, route or city so parallel
tests are unaffected. For each mode I assert the error code the agent sees
(`SUPPLIER_TIMEOUT` 504, `SUPPLIER_ERROR` 502, `SUPPLIER_BAD_RESPONSE` 502) and then no side
effects: no booking, no wallet movement, no seat held.

## UI

**11. How do you make Selenium tests stable?**
- Locators are `data-testid` only.
- Waits are explicit only (implicit wait is 0, so the two never compound).
- Each test gets its own browser.
- Test data is created through the API, and the session is injected into localStorage, so only
  the login tests use the login form.
- Date inputs are set through React's native value setter, because typed dates depend on the
  OS locale.

On top of that, the root cause of the one real flake was found and fixed (next question).

**12. Tell me about a flaky test you fixed.**
Clicks after login sometimes did nothing. Screenshots showed no overlay and the DOM looked
normal. The cause was Chrome's password-manager and leak-detection bubble: the demo password is
on public breach lists, so Chrome popped up a warning after login that swallowed input. Adding
waits or retries would have hidden it. The driver factory now turns off the password manager and
leak detection in the test profile (D26), and the suite has since passed three runs in a row
with no reruns.

**13. Why only one UI rerun, and none for API tests?**
A browser test can fail for reasons outside the system, such as a slow runner, so one rerun is
allowed and it shows up in junit and Allure. An API test that fails intermittently usually means
a race in the system or a dependency between tests. Those are exactly the bugs this suite
hunts, so a retry would hide them (D28). A test needing reruns two nights running goes to
quarantine with an issue.

**14. What do your page objects return?**
The next page object, or plain data. `SearchPage.search_flights()` returns which outcome
appeared (`results-list`, `results-empty` or `results-error`), and `select(id)` returns a
`BookingPage`. Tests read as the agent's journey and never touch `By` or `WebDriverWait`.
Assertions stay in tests, not in page objects.

## TDD and process

**15. Show me TDD in this repository.**
The travel-date change feature. First commit: `docs/acceptance/booking_modification.md`
(Given/When/Then AC-01..AC-14, rules R1-R13). Second: `test: ... (red)`, with 19 API tests and
the unit tests, and the API tests failing with 404. Third: `feat: ... (green)`, the simplest code
that passes. Fourth: `refactor:`, which split a 100-line method into named steps and shared
helpers with create and cancel; behaviour unchanged, and the bug-isolation check re-run for the
touched paths. `git log --oneline` shows the sequence.

**16. What did the TDD cycle catch?**
Two things. Writing AC-05 (not enough money for the difference) forced the reserve-first,
release-last order: releasing the old seat first could strand the customer with no seat (D25).
And the red tests themselves had one wrong assumption about the validation-error shape, which
the green step surfaced and the commit message records.

**17. How would you test a feature from a vague requirement?**
Turn it into examples first: write Given/When/Then with concrete numbers, list the rules,
mark what is out of scope, and get it agreed. Then map scenarios to test layers: rules to unit
tests, flows to API tests, one journey to UI. The acceptance doc for the date change is the
template. The AI tool helps draft the case table from that document, but a person reviews it.

## Performance

**18. What did your load tests show?**
On a laptop: at 20 concurrent agents, about 34 req/s with p95 56 ms and no errors. In the spike
(5 to 65 agents in 2 s) throughput rose to about 75 req/s, p50 went from 13 to about 316 ms,
there were still no errors, and latency recovered within the next 15 s window. That is
queueing, not failure; the capacity is about 75 req/s on this hardware. With the supplier
1 s slower, bookings took about 2 s because the quote and the reserve are sequential calls,
and throughput fell to 12 req/s. Details are in `PERFORMANCE_REPORT.md`.

**19. p90 vs p95 vs average?**
The average hides the tail: one 2 s booking among a hundred 50 ms searches barely moves it.
p95 says one request in twenty is slower than this, and that is what users notice and what
SLAs are written against. Reports quote p90 and p95 per endpoint, because a fast search can
mask a slow booking in the overall number.

**20. How do you design a load test?**
Model the real journey and mix (search far more than book), use think time, and choose a
closed model (fixed users) or an open model (fixed arrival rate) deliberately. Keep the data
sustainable: here every booking is cancelled, so seats and money return and the soak can run
indefinitely. Set SLAs before the run; `run_jmeter.py` exits 1 on a breach. Never test from the
GUI, and always compare against a baseline.

## Tools and CI

**21. What runs in CI, and when?**
- **Every push** (about 5 min): lint, frontend build, unit tests, then smoke and contracts
  against docker-compose.
- **main and nightly**: everything, including Selenium headless and Newman, with one Allure
  report. Each suite runs even if an earlier one failed, and the final verdict step fails if
  any did.
- **Manual**: performance and the bug hunt. The bug hunt's test step is expected to fail; its
  verdict is "10/10 bugs caught".

**22. Why Postman when you already have pytest API tests?**
Different audience. Developers and support reproduce issues in Postman, and a collection
documents the API with working examples. The collection uses its own isolated setup, chains
variables, runs tests on every request plus envelope and latency checks at collection level,
and has a CSV-driven folder for the passenger-mix matrix. Newman runs it in CI with an
htmlextra report. The collection is generated from a Python file so its scripts get reviewed
in diffs.

**23. How do you use AI in testing without trusting it blindly?**
`tools/ai_testgen` sends the acceptance criteria and a condensed OpenAPI spec to an LLM on
Groq and asks for strict JSON. The output is validated against a schema, given one repair
round-trip, and then rendered to markdown, CSV and skipped pytest skeletons by plain code; the
model never writes files. Drafts are git-ignored and outside the test paths. The committed
sample includes review notes on what it got right and what it invented. It speeds up the
first draft; a person still owns the test design.

## Behavioural

**24. You find a critical bug the day before release. What do you do?**
Reproduce it with the smallest steps, then write it up: impact, evidence (request id, logs, the
failing test), and who is affected, not just "it's broken". Tell the owner and the release
decision-maker straight away with the facts, and say what I don't know yet. Give options:
fix and re-test the risky area, ship with a mitigation such as a feature flag or validation,
or delay. The business makes the call. Afterwards, add the test that would have caught it
earlier. Examples are in `docs/BUG_REPORTS/`.

**25. How do you decide what not to automate?**
Automate what is repeated, high-risk, or needs precision (refund boundaries to the second,
concurrency). Do not automate one-off exploratory sessions, visual polish, or flows that change
weekly. Do not push business rules up into UI tests when an API or unit test proves them more
cheaply and reliably. Every automated test is code someone maintains, so it has to earn its
place by catching something.
