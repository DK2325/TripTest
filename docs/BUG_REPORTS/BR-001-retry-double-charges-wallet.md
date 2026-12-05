# BR-001: Retried booking creates a second booking and charges the wallet twice

| Field | Value |
|---|---|
| Severity / Priority | Critical / P1 |
| Component | booking-service, `POST /bookings` (idempotency) |
| Build | `BUG_MODE=true` (seeded BUG-01) |
| Found by | `tests/edge/test_idempotency.py` (3 tests) |

## Summary
Sending the same booking request twice with the same `Idempotency-Key` creates two
confirmed bookings and debits the wallet twice. Clients retry POSTs on timeouts, so in
production this turns every slow network into a double charge.

## Preconditions
Agent with wallet balance 100,000; flight with 20 seats at 5,000.

## Steps
1. `POST /bookings` with `Idempotency-Key: <uuid>` and a one-adult body.
2. Repeat the identical request with the same key (simulating a client retry).
3. `GET /bookings` and `GET /wallet/transactions`.

## Expected
Step 2 returns **200** with header `Idempotent-Replayed: true` and the **same** booking id.
One booking, one DEBIT of 5,000, balance 95,000.

## Actual
Step 2 returns **201** with a **new** booking id. Two bookings, two debits, balance 90,000.

## Evidence
```
POST /bookings -> 201  id=TCC4970B8E  rid=de6628c00aa44d16
POST /bookings -> 201  id=TCB9C82C10  rid=98672cc5133f427a   (same key, same body)
bookings total: 2, wallet balance: 90000.0
ledger: DEBIT 5000.0 TCB9C82C10
        DEBIT 5000.0 TCC4970B8E
        TOPUP 100000.0 OPENING-BALANCE
```

## Impact
Agents are charged twice and seats are held twice. Each case needs a manual refund and
cancellation, plus a support contact. Wallet dedupe does not help, because each booking id is
a new reference.

## Notes for the developer
`BookingService.create()` reads the header but does not use it for the lookup or store it on
the row, so the unique `(agent_id, idempotency_key)` constraint never fires.

## Guarded by
`test_retry_with_same_key_returns_original_and_charges_once`,
`test_concurrent_retries_create_one_booking`, `test_same_key_with_different_body_is_rejected`.
