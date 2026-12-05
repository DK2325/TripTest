# BR-002: Any agent can read another agency's booking, including passport numbers

| Field | Value |
|---|---|
| Severity / Priority | Critical / P1 (security, personal data) |
| Component | booking-service, `GET /bookings/{id}`, `GET /bookings/{id}/refund-preview` |
| Build | `BUG_MODE=true` (seeded BUG-03) |
| Found by | `tests/edge/test_access_control.py` (3 tests) |

## Summary
An authenticated agent can fetch any booking by id, including bookings made by other
agencies. The response includes passenger names, dates of birth and passport numbers.
Booking ids are short (`TC` + 8 hex), so they can be enumerated.

## Steps
1. Agent A creates a booking and gets id `TC5B3174EF`.
2. Agent B (a different agency) logs in and calls `GET /bookings/TC5B3174EF`.

## Expected
**404 `BOOKING_NOT_FOUND`**, identical to a booking that does not exist, so ids cannot be
probed.

## Actual
**200** with Agent A's full booking.

## Evidence
```
GET /bookings/TC5B3174EF -> 200  rid=0a0f6ae922ca404e   (token of agent B)
{"id":"TC5B3174EF","type":"flight","status":"CONFIRMED","total_amount":5000.0, ... "passengers":[...]}
```

## Impact
Personal data breach across agencies (reportable under data-protection law), leaking
competitors' customer lists and prices. Cancelling another agent's booking is still blocked,
because `cancel` checks ownership; reading and the refund preview are not.

## Notes for the developer
`BookingService.get()` looks the booking up by primary key only. It should go through the
same owner-scoped query as `cancel` (`get_for_agent`). Suggest one ownership-checked lookup
used by every route that takes a booking id, plus a test per route.

## Guarded by
`test_agent_cannot_read_another_agents_booking`, `test_agent_cannot_preview_another_agents_refund`,
`test_foreign_and_missing_ids_are_indistinguishable`; Postman folder 08.
