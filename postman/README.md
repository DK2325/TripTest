# Postman / Newman

The same agent journey as the pytest API suite, in the tool many QA teams use day to day.

| File | Purpose |
|---|---|
| `TripTest.postman_collection.json` | the collection (import into Postman) |
| `build_collection.py` | source of the collection: scripts live here as readable JavaScript |
| `environments/local.postman_environment.json` | services on this machine |
| `environments/ci.postman_environment.json` | CI: same hosts, looser response-time budget |
| `data/booking_validation.csv` | passenger-mix matrix for the data-driven folder |

## Run

```bash
make up                      # services running
cd postman
npm ci                       # newman + htmlextra reporter, pinned by package-lock.json
npm run test:local           # whole collection  -> newman/report.html, newman/junit.xml
npm run test:data            # folder 09 once per CSV row -> newman/data-report.html
```

After editing `build_collection.py`: `npm run build` (or `python build_collection.py`).

## What it shows

- **Folders**: 00 Health, 01 Setup, 02 Auth, 03 Search, 04 Booking, 05 Fare change,
  06 Change travel date, 07 Cancellation, 08 Access control, 09 Validation (data-driven).
- **Pre-request scripts**: random route codes, ISO dates, passenger bodies, a fresh
  Idempotency-Key per booking, `X-Mock-Now` instants computed from the booking's departure.
- **Tests on every request**, plus two collection-level tests on every response: response time
  within `max_response_ms`, and the standard error envelope on any 4xx/5xx.
- **Chaining**: the agent, token, flight ids, booking id and running total flow between
  requests through collection variables (e.g. the wallet check computes the expected balance
  from the booking total captured two requests earlier).
- **Isolation**: setup creates its own agent and flights on a random `Q??` route through the
  test hooks, so runs never collide with each other, the pytest suite or seeded data.
- **Data-driven**: folder 09 is self-contained; with `-d` each CSV row creates a flight and
  books the row's passenger mix, expecting the row's status and error code.
