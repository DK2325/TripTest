# BR-005: Overnight flights show an arrival before the departure

| Field | Value |
|---|---|
| Severity / Priority | High / P2 |
| Component | booking-service, flight local times (search results and booking `details`) |
| Build | `BUG_MODE=true BUGS=BUG-06` (seeded BUG-06) |
| Found by | `tests/edge/test_timezones.py` (3 midnight-crossing cases and booking details) |

## Summary
For flights that land after local midnight, the arrival keeps the departure **date**. A DEL to
DXB flight leaving 22:30 IST on 17 Dec and landing 00:45 GST on 18 Dec shows
`arrival_local 2026-12-17T00:45+04:00`, 22 hours before it departs, and `arrival_day_offset`
is 0, so the portal shows no "+1" badge.

## Steps
1. Create a flight departing 22:30 Asia/Kolkata, 225 minutes, arriving in Asia/Dubai.
2. Book it; read `details.departure_local`, `details.arrival_local`, `details.arrival_day_offset`.

## Expected
`arrival_local 2026-12-18T00:45:00+04:00`, `arrival_day_offset 1`.

## Actual
```
depart_at (UTC) 2026-12-17T17:00:00Z   arrive_at (UTC) 2026-12-17T20:45:00Z
booking TC2A85B94C  rid=705ba1bf2cbd4e67
departure_local 2026-12-17T22:30:00+05:30
arrival_local   2026-12-17T00:45:00+04:00   <- wrong date
arrival_day_offset 0                         <- should be 1
```

## Impact
Agents book hotel check-ins and airport transfers for the wrong day, and the customer
arrives to no room. It affects every red-eye, a large share of Gulf and South-East Asia routes.

## Notes for the developer
The arrival date is taken from the departure's local date while the time comes from the
destination zone. Convert the full UTC instant to the destination zone, and compute the
offset by comparing local dates.

## Related finding
With **all** bugs on, this flight cannot even be found by search: BUG-09 (pagination drops
the last result) removes the only result. One bug can hide another, which is why each bug is
also verified alone (`tools/bug_isolation.py`).

## Guarded by
`test_arrival_local_date_and_day_offset[DEL-DXB-red-eye|domestic-past-midnight|BLR-SIN-overnight]`,
`test_booking_details_carry_the_correct_arrival`; UI `test_red_eye_shows_next_day_arrival_badge`.
