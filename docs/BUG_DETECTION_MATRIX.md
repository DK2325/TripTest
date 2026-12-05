# Bug detection matrix

Which tests catch each seeded bug ([SEEDED_BUGS.md](SEEDED_BUGS.md)), proved two ways:

1. **All bugs on** (`BUG_MODE=true`, `make test-bughunt`): `tools/bug_hunt_report.py` reads
   the `catches` markers from the junit file. Result: **10/10 caught** (54 failed, 442
   passed across the non-UI suites).
2. **One bug at a time** (`python tools/bug_isolation.py`): each bug is switched on alone
   (`BUGS=BUG-xx`) and only its targeting tests run (`pytest --bug BUG-xx`). Result:
   **10/10 caught in isolation**, and every one of the 32 targeting tests failed against its
   own bug.

## Matrix

| Bug | What | Caught by (pytest, `catches` marker) | Isolation: failing / targeting | Also visible in |
|---|---|---|---|---|
| BUG-01 | Same Idempotency-Key retried creates a second booking and debit | edge/test_idempotency: `retry_with_same_key...`, `concurrent_retries...`, `same_key_with_different_body...` | 3 / 3 | Postman 04 (replay must return 200) |
| BUG-02 | Refund wrong at exactly 72 h and exactly 24 h | edge/test_refund_boundaries: `refund_preview_at_boundary[exactly-72h, exactly-24h]`, `cancellation_refund_at_boundary[exactly-72h, exactly-24h]` | 4 / 4 | Postman 07 (exact 72 h and 24 h previews) |
| BUG-03 | IDOR: any agent reads any booking | edge/test_access_control: `cannot_read...`, `cannot_preview...refund`, `foreign_and_missing_ids_are_indistinguishable` | 3 / 3 | Postman 08 |
| BUG-04 | Re-priced fare ignored, stale price charged | edge/test_fare_change: `reported_not_silently_charged`, `accepting_the_new_fare...`, `hotel_fare_change...` | 3 / 3 | UI fare-change tests; Postman 05 |
| BUG-05 | Return date before departure accepted | api/test_search: `return_before_departure_is_rejected` | 1 / 1 | Postman 03 |
| BUG-06 | Arrival after local midnight keeps the departure date | edge/test_timezones: `arrival_local_date_and_day_offset[3 midnight-crossing cases]`, `booking_details_carry_the_correct_arrival` | 4 / 4 | UI `red_eye_shows_next_day_arrival_badge` |
| BUG-07 | Concurrent bookings oversell the last seat | edge/test_concurrency: `last_seat_is_sold_exactly_once`, `three_seats_six_buyers` | 2 / 2 | - |
| BUG-08 | More infants than adults accepted | api/test_bookings: `invalid_passenger_mix_is_rejected[2 cases]`; api/test_search: `search_rejects_more_infants_than_adults` | 3 / 3 | Postman 09 data row "two infants one adult" |
| BUG-09 | Pagination drops the last result | api/test_search: 3 pagination tests; edge/test_boundaries: `paging_through_four_results[page size 1-5]` | 8 / 8 | UI pagination; many single-result searches |
| BUG-10 | Cancelling again refunds again | edge/test_boundaries: `second_cancel_is_rejected_and_refunds_once` | 1 / 1 | Postman 07 "Cancel again" |

## Notes

- **Why the edge suite catches most bugs.** Seeded bugs sit where real ones do: at boundaries,
  under concurrency, around retries and across time zones, and the happy path rarely reaches
  those places. 7 of the 10 bugs are caught only by the edge suite.
- **Concurrency needs forced overlap.** BUG-07 and the concurrent BUG-01 test use a
  `threading.Barrier`; without it a race test can pass by luck on a buggy build (D21).
- **Bugs mask each other.** With all bugs on, BUG-09 removes the only search result, so a
  search-based check for BUG-06 cannot even see the flight. The booking-details test still
  catches it, and the isolation run proves each bug independently (D22).
- **Exact `catches` scoping.** Only the parametrised cases that cross midnight are marked for
  BUG-06; the same-day case (`same-day-westbound`) is a control that passes with BUG-06 on
  alone. Marking it would claim a detection that does not happen. (With all bugs on it fails
  too, but through BUG-09: the search loses its only result.)
- **Failures read as product defects, not broken tests.** Code that takes the first item of a
  result or looks up a row goes through `first()` / `present()` in `tests/core/assertions.py`,
  so an empty search fails as an assertion ("expected at least 1 flight for DEL-DXB on
  2027-01-17 (total says 1), got 0") instead of an `IndexError` that Allure files as broken.
  In bug mode Allure shows 65 failed, 0 broken.
- **Unit tests run with bugs off by design** (an autouse fixture forces `BUG_MODE=false`). One
  unit test switches BUG-04 on deliberately to document what the bug does.
- **UI with bugs on**: 11 of 23 UI tests fail (journey, pagination, fare change, red-eye
  badge, and the flows that depend on finding a single search result, including both date
  changes: BUG-09 drops the only flight on the new date). The UI suite is not part
  of the bug-hunt verdict, because UI tests are not the cheapest place to catch business-rule
  bugs.

## Reproduce

```bash
make up-bugs && make test-bughunt          # writes reports/bug_hunt.md, exit 1 unless 10/10
python tools/bug_isolation.py              # writes reports/bug_isolation.md; restores clean build
pytest --bug BUG-07 -v                     # the tests for one bug
```
