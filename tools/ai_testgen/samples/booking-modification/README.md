# Sample run: travel-date change

Input: [`docs/acceptance/booking_modification.md`](../../../../docs/acceptance/booking_modification.md)
and the `/bookings` endpoints of `docs/openapi/booking-service.json`.
Model `openai/gpt-oss-120b` on Groq, one call, 2,379 prompt + 3,072 completion tokens, valid
JSON on the first attempt (no repair round needed). 15 cases.

| File | Content |
|---|---|
| `test_cases.md` / `test_cases.csv` | the case table (ID, title, preconditions, steps, expected, priority, type, covers) |
| `test_booking_modification_draft.py` | skipped pytest skeletons, one per case |
| `design.json` | the validated model output everything else is rendered from |
| `generation.json` | model, calls, token counts |

## Review notes

The output is a useful first draft, not a test suite. Compared with the acceptance criteria
and the hand-written suite (`tests/api/test_booking_modification.py`, 19 tests):

**Good**
- Covers AC-01 to AC-12 with the exact status and error codes from the AC (`FARE_CHANGED`,
  `MODIFICATION_WINDOW_CLOSED`, `MODIFICATION_NOT_SUPPORTED`...); no invented error codes.
- Both sides of the 24 h boundary (TC-07 at exactly 24 h, TC-08 at 23:59:59).
- TC-05 gets the subtle part right: after a failed payment the old seat stays held and nothing is
  held on the new flight.
- Sensible priorities: every money-moving case is P1.

**Wrong, would mislead if adopted as-is**
- **TC-10 has an impossible precondition**: the infant (born 2025-08-01) is already 2 on the
  original departure date, so that booking could never have been created. The point of AC-09 is
  a 2nd birthday *between* the old and the new date.
- **TC-14 invents an `Idempotency-Key` header** for the PATCH, which the API does not have, and
  expects the retry to repeat `fare_difference 1200`. Per R11 the retry is a no-op that returns
  `wallet_action NONE` and a difference of 0.
- TC-15 is tagged AC-11; it is R11 / AC-12.
- Booking and flight ids (`BKG123`, `FL-6G7H8I9J`) do not match the real formats
  (`TC` + 8 hex, `FL-` + hex). They are placeholders, but they would fail format validation if
  used literally.

**Missing**
- AC-13 (cancellation after a change refunds the *new* total), AC-14 (supplier failure during
  the change), R6 pricing with infants, R4 "target flight has already departed", and a second
  change using reference `MOD2`. All five are in the hand-written suite.

**Verdict**: it saved roughly the first hour of case writing and found nothing the human
suite missed. About a third of the cases needed correcting, and two would have encoded wrong
behaviour. That is why the tool's output is drafts, skipped by default, and reviewed by a person.
