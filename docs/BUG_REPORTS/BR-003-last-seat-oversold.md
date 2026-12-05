# BR-003: Concurrent bookings oversell the last seat

| Field | Value |
|---|---|
| Severity / Priority | Critical / P1 |
| Component | supplier-service, `POST /inventory/{id}/reserve` (via `POST /bookings`) |
| Build | `BUG_MODE=true` (seeded BUG-07) |
| Found by | `tests/edge/test_concurrency.py` (2 tests) |

## Summary
When several agents book the last seat at the same moment, all of them succeed. A flight
with one seat was sold six times, and the inventory still reads 0 seats left.

## Steps
1. Create a flight with `seats: 1`.
2. Six agents submit `POST /bookings` for it simultaneously (threads released together by a
   barrier).
3. Read the flight's `seats_available`.

## Expected
Exactly one 201; five 409 `SOLD_OUT`; `seats_available` 0; one wallet charged.

## Actual
```
statuses: [201, 201, 201, 201, 201, 201]
seats_available: 0
```
Six confirmed bookings and six charged wallets for one seat. The counter hides the problem: it
reads 0, not -5, because the concurrent writes overwrite each other.

## Impact
Five passengers turn up for seats that do not exist, so they are denied boarding with
compensation and rebooking costs. It happens exactly when demand is highest (sales, last
seats).

## Notes for the developer
Reserve reads `seats_available`, checks it, then writes `available - quantity` (a
read-check-write race; a simulated pricing call widens the window). Fix: one conditional
update, `UPDATE flights SET seats_available = seats_available - :q WHERE id = :id AND
seats_available >= :q`, and treat 0 rows updated as sold out.

## Note on test design
A naive threaded test may pass on a buggy build because the threads do not overlap. The test
uses `threading.Barrier` so all six requests leave together; it fails on every run with this
build.

## Guarded by
`test_last_seat_is_sold_exactly_once`, `test_three_seats_six_buyers`.
