# Test plan: TripTest B2B booking platform

## 1. Scope

**In scope**: booking-service (auth, search, booking, cancellation, travel-date change, wallet
view), wallet-service (balance, debit, refund, ledger), supplier-service (search, quote,
reserve, release, failure modes), the agent portal (React), and the contracts between them.

**Out of scope**: payment gateways and real supplier APIs (the supplier is a mock by design),
infrastructure (TLS, gateways, autoscaling), accessibility audits and cross-browser runs
(Chrome only), and security testing beyond authorisation (no penetration testing or fuzzing).

## 2. Risks that drive the testing

Ranked by what an incident would cost a B2B travel platform.

| # | Risk | Impact | Where it is tested |
|---|---|---|---|
| R1 | Agent charged twice for one booking (retries, double clicks) | money, trust | edge/test_idempotency, unit, Postman 04 |
| R2 | Seat sold twice when agents race for the last one | ops cost, customer stranded | edge/test_concurrency (thread barrier) |
| R3 | Agent sees or cancels another agency's booking | data breach (PII, passports) | edge/test_access_control, Postman 08 |
| R4 | Wrong refund at policy boundaries (72 h, 24 h) | money, disputes | edge/test_refund_boundaries, unit/test_policy |
| R5 | Stale price charged after the supplier re-prices | revenue leak or overcharge | edge/test_fare_change, UI fare dialog |
| R6 | Supplier slow, down or sending garbage | failed bookings, held seats, partial charges | edge/test_supplier_failures, unit/test_clients |
| R7 | Wrong local date or time around midnight and across time zones | missed flights | edge/test_timezones, UI +1 badge |
| R8 | Invalid passenger mix accepted (infant without adult, no passport abroad) | denied boarding | api/test_bookings, Postman 09 (data-driven) |
| R9 | Services drift apart (field renamed, type changed) | outage after deploy | contract suite |
| R10 | Slow under peak load (sale days) | lost sales | JMeter load, spike, soak |
| R11 | Date change charges or refunds the wrong difference, or moves a leg outside its trip | money, stranded traveller | api/test_booking_modification, unit/test_modification_logic, UI test_change_travel_date |

## 3. Approach: the test pyramid

| Layer | Tool | Count | Runs in | What it proves |
|---|---|---|---|---|
| Unit | pytest + pytest-mock | 153 | < 10 s, no services | business rules and orchestration (mocks at the network boundary, an in-memory fake repository) |
| Contract | jsonschema | 72 | seconds | each provider honours its schema; the consumer's view of supplier and wallet holds; mocks match reality |
| API | pytest + requests | 188 | ~30 s parallel | every endpoint, positive and negative, through the public API |
| Edge | pytest + threads + X-Mock-Now | 74 | ~15 s | the risk list above, to the second and under concurrency |
| DB | PyMySQL | 9 | seconds | what the API says is what is stored (ledger, precision, UTC) |
| UI | Selenium (POM) | 23 | ~50 s, 4 browsers | the agent's journey and what they see when things fail |
| Postman | Newman | 37 requests / 125 assertions + 9-row data matrix | ~10 s | the same journey in the tool QA teams share with developers |
| Performance | JMeter | 5 scenarios | 20 s to 10 min | latency, throughput and errors under load, spike, soak, slow supplier |

Most checks sit low in the pyramid. UI tests cover journeys and what the agent sees, not
business rules, which are already covered more cheaply below.

## 4. Test design techniques

- **Boundary value analysis**: refund at 72 h +1 s / exactly 72 h / 72 h -1 s / 24 h / 23:59:59;
  ages on the 2nd and 12th birthday; balance equal to the fare and one paisa short; 9 vs 10
  seated passengers; 30 vs 31 nights; last seat; pagination at every page size.
- **Equivalence partitioning**: passenger mixes, domestic vs international, flight vs hotel;
  for a new travel date: valid, in the past, after the return leg, before the outbound leg.
- **State transitions**: PENDING -> CONFIRMED -> CANCELLED, with every illegal transition
  (cancel twice, change a cancelled booking).
- **Decision tables**: refund percentage x time to departure; date change x fare difference
  sign (charge, refund, none).
- **Error guessing and fault injection**: supplier 500, timeout, malformed JSON, sold out,
  price change, each scoped to one item so tests stay parallel-safe.
- **Concurrency**: thread barrier so requests truly overlap (oversell, duplicate retries).
- **Negative and security**: missing and expired tokens, another agent's booking ids, reused
  idempotency keys with a different body.

## 5. Test data

- Every test creates its own agent (`POST /admin/agents`, known balance) and its own inventory
  on a random route or city (`POST /admin/flights`, `/admin/hotels`), so tests are independent,
  parallel-safe and repeatable on a dirty database.
- Time is controlled per request with the `X-Mock-Now` header, never by changing a clock.
- Seeded demo data (3 agents, DEL-BOM, DEL-DXB, BLR-SIN, hotels in Goa, Dubai and Bangkok) is
  used only for read-only checks and demos; `make seed` restores it.
- Faker (`en_IN`) for names; mock JSON in `tests/data/mock_json` was captured from the real
  services and is validated against the consumer contracts.

## 6. Environments

| Environment | How | Used for |
|---|---|---|
| local | `make up` (docker compose), `TEST_ENV=local` | development, all suites |
| ci | the same compose file on GitHub runners, `TEST_ENV=ci` (headless, longer timeouts) | CI workflows |
| bug mode | `BUG_MODE=true` (all ten bugs) or `BUGS=BUG-03` (one) | proving the suite catches bugs |

## 7. Entry and exit criteria

**Entry**: stack healthy (`/health` on all services), seed data loaded, smoke suite green.

**Exit for a release**:
- Unit, contract, API, edge, DB and UI suites 100% green on the clean build (UI may use its one
  rerun; a test that needs it two nights running goes to quarantine with an issue).
- Bug hunt: 10/10 seeded bugs caught.
- Newman collection and data matrix green.
- JMeter load scenario within SLA (p95 < 800 ms, errors < 1%).
- No open P1 defects; P2 defects have an owner and a date.

## 8. Defect management

Severity describes impact, priority describes urgency. Reports follow the template in
`docs/BUG_REPORTS/` (summary, environment, steps, expected, actual, evidence with request
ids, impact, root-cause hint). Request ids (`X-Request-ID`) tie a failing test's Allure
attachment to the exact service log lines.

## 9. Reporting

- Allure for pytest suites: steps, request/response attachments, screenshots, environment.
- Newman htmlextra for Postman, JMeter HTML dashboard for performance.
- `reports/bug_hunt.md` and `reports/bug_isolation.md` for the seeded-bug runs.
- GitHub Actions job summaries for each workflow.

## 10. Automation in CI

See `docs/DECISIONS.md` D28 (rerun policy) and D29 (CI layers): every push runs lint, unit,
smoke and contracts; main and nightly run the full regression with UI and Newman; performance
and the bug hunt are manual workflows.

## 11. Portal: change travel date

Booking history offers **Change date** on confirmed flight bookings
(`/bookings/{id}/change-date`). The agent picks a date, sees the other flights on the same
route that day, and for the one they choose sees the current total, the new total and the
fare difference with what happens to the wallet (charge, refund or nothing) before
confirming. After confirming, the screen shows the updated booking and the wallet balance.

| Test (`tests/ui/test_change_travel_date.py`) | Checks |
|---|---|
| dearer flight charges the difference | preview +INR 1,200 "will be charged"; result CHARGED, new total, balance; API booking, count and wallet agree; history shows the new date |
| cheaper flight refunds the difference | preview -INR 900 "will be refunded"; result REFUNDED; API agrees |
| invalid new date (3 cases) | in the past, after the return leg, before the outbound leg: explained on screen, no search, booking and wallet unchanged |

The fare rules, the change window, sold out, insufficient funds and the rest are tested at
the API (AC-01..AC-14) and unit level; the UI tests check what the agent sees and sends.

**Limitation, by design for now**: outbound and return are separate bookings, and the server
does not know they form one trip. The "not after the return / not before the outbound" rule
is therefore enforced by the portal only, which pairs a booking with the agent's nearest
confirmed flight on the reverse route. The API alone would accept such a change. Linking
legs into a trip on the server is the fix; it is listed as a known gap.

