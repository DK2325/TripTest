# Seeded bugs

`BUG_MODE=true` switches on ten realistic defects. Each one is guarded by
`is_active(Bug.X)` in `services/common/bugs.py`, so the clean code path and the buggy path
sit next to each other and are easy to show in an interview. `BUGS=BUG-03,BUG-07` turns on
only a subset.

```bash
make up-bugs            # BUG_MODE=true docker compose up -d --build --wait
make test-bughunt       # expected to fail; writes reports/bug_hunt.md
make up                 # back to the clean build
```

| ID | Bug | Where | Endpoint | Severity | Why it is realistic |
|---|---|---|---|---|---|
| BUG-01 | Retrying a booking with the same `Idempotency-Key` creates a second booking and debits the wallet again | `booking_service/logic.py` `create()` | `POST /bookings` | Critical | Idempotency key read but never stored/checked after a refactor; mobile clients retry on timeouts |
| BUG-02 | Refund is wrong at the exact policy boundaries: exactly 72h gets 100% (should be 50%), exactly 24h gets 0% (should be 50%) | `booking_service/policy.py` `refund_percentage()` | `POST /bookings/{id}/cancel`, `GET /bookings/{id}/refund-preview` | High | Classic `>` vs `>=` mix-up |
| BUG-03 | IDOR: any logged-in agent can read any other agent's booking by id | `booking_service/logic.py` `get()` | `GET /bookings/{id}`, `GET /bookings/{id}/refund-preview` | Critical | Lookup by primary key without the ownership filter; leaks passenger PII and passport numbers |
| BUG-04 | When the supplier re-prices at booking time, the fare change is ignored and the agent is charged the stale search price | `booking_service/logic.py` `_confirmed_price()` | `POST /bookings` | High | Revenue loss; the supplier bills the new price |
| BUG-05 | Flight search accepts a return date before the departure date | `booking_service/policy.py` `validate_return_date()` | `GET /flights/search` | Medium | Validation dropped from one entry point |
| BUG-06 | Arrival date is wrong for flights landing after local midnight (shows the departure date; `arrival_day_offset` is 0) | `booking_service/timeutils.py` `flight_local_times()` | `GET /flights/search`, booking `details` | High | Date and time combined from different time zones; passengers miss hotel check-ins |
| BUG-07 | Race condition: concurrent bookings of the last seat all succeed (oversell) | `supplier_service/main.py` `_reserve_check_then_write()` | `POST /inventory/{id}/reserve` (via `POST /bookings`) | Critical | Read-check-write instead of an atomic conditional `UPDATE` |
| BUG-08 | Bookings with more infants than adults are accepted (an infant without an adult lap) | `booking_service/policy.py` `validate_counts()` | `POST /bookings`, `GET /flights/search` | Medium | Airline safety rule; supplier would reject at ticketing |
| BUG-09 | Paginated search results silently drop the last result | `booking_service/policy.py` `paginate()` | `GET /flights/search`, `GET /hotels/search` | Medium | Off-by-one in the slice end; the cheapest or latest option may vanish |
| BUG-10 | A cancelled booking keeps affecting the wallet: cancelling it again issues another refund | `booking_service/logic.py` `cancel()` | `POST /bookings/{id}/cancel` | Critical | Missing status guard plus a non-deterministic refund reference defeats wallet dedupe |

Which tests catch each bug is in [BUG_DETECTION_MATRIX.md](BUG_DETECTION_MATRIX.md).
