# Feature: change the travel date of a flight booking

**As** a travel agent
**I want** to move a confirmed flight booking to another date on the same route
**so that** my customer keeps the booking, and the wallet is charged or refunded only the fare difference.

## API

`PATCH /bookings/{booking_id}/travel-date` (bearer token)

```json
{ "new_item_id": "FL-3F2A9C10", "expected_unit_price": 6200.00 }
```

`expected_unit_price` is the fare the agent saw for the new flight. It is re-confirmed with the
supplier exactly like a new booking.

`200 OK` returns:

```json
{
  "booking": { "...": "the updated booking, same shape as GET /bookings/{id}" },
  "previous_item_id": "FL-11B07D3E",
  "previous_travel_start": "2027-01-15T17:00:00Z",
  "previous_total": 5000.00,
  "new_total": 6200.00,
  "fare_difference": 1200.00,
  "wallet_action": "CHARGED"
}
```

`wallet_action` is `CHARGED` (difference debited), `REFUNDED` (difference credited) or `NONE`.
`booking.modification_count` counts successful changes.

## Business rules

| # | Rule |
|---|---|
| R1 | Only flight bookings can be changed. Hotels return `422 MODIFICATION_NOT_SUPPORTED`. |
| R2 | Only `CONFIRMED` bookings. A cancelled booking returns `409 ALREADY_CANCELLED`. |
| R3 | Changes close **24 hours** before the current departure. At exactly 24h a change is still allowed; one second less returns `422 MODIFICATION_WINDOW_CLOSED`. |
| R4 | The new flight must be on the same origin and destination and must not have departed (`422 VALIDATION_ERROR`, field `new_item_id`). |
| R5 | The new fare is re-confirmed. A different price returns `409 FARE_CHANGED` with the current price, the new total and the difference. Nothing changes. |
| R6 | The new total uses the normal pricing: unit fare x seated passengers + 10% per infant. |
| R7 | A higher fare debits the difference; a lower fare refunds the difference; an equal fare moves no money. Wallet reference is `{booking_id}:MOD{n}`, so a retried call can never move money twice. |
| R8 | If the wallet cannot pay the difference (`402 INSUFFICIENT_FUNDS`) or the supplier fails, the booking stays exactly as it was and no seats stay held on the new flight. |
| R9 | Seats are held on the new flight before money moves, and released on the old flight only after the change succeeds. |
| R10 | Passenger types are re-checked against the new date: an infant who turns 2 before the new date must be re-booked as a child (`422 VALIDATION_ERROR`). |
| R11 | Moving to the flight the booking is already on is a no-op: `200`, `wallet_action NONE`, count unchanged. A retried request is therefore safe. |
| R12 | Another agent's booking returns `404 BOOKING_NOT_FOUND`. |
| R13 | A later cancellation uses the **new** departure time and the **new** total for the refund policy. |

## Scenarios

### AC-01 Higher fare is charged
- **Given** a confirmed one-adult booking at INR 5,000, 10 days out, and a wallet balance of B
- **And** a flight on the same route 3 days later at INR 6,200
- **When** the agent changes to that flight confirming INR 6,200
- **Then** the response is 200 with `fare_difference 1200.00` and `wallet_action CHARGED`
- **And** the booking shows the new flight, the new departure, total INR 6,200 and `modification_count 1`
- **And** the wallet balance is B - 1,200, with one DEBIT referenced `{id}:MOD1`
- **And** one seat is held on the new flight and the old flight's seat is released

### AC-02 Lower fare is refunded
- **Given** a confirmed booking at INR 5,000
- **When** the agent changes to a same-route flight at INR 4,100
- **Then** `fare_difference -900.00` and `wallet_action REFUNDED`
- **And** the wallet is credited INR 900 with reference `{id}:MOD1`

### AC-03 Same fare moves no money
- **When** the agent changes to a same-route flight at INR 5,000
- **Then** `wallet_action NONE`, `fare_difference 0`, no new wallet transaction, `modification_count 1`

### AC-04 Fare changed since search
- **Given** the supplier now prices the new flight 12% higher than the agent saw
- **When** the agent submits the old price
- **Then** 409 `FARE_CHANGED` with `current_unit_price`, `new_total` and `fare_difference`
- **And** the booking, wallet and both flights' seats are unchanged

### AC-05 Not enough money for the difference
- **Given** a wallet that cannot cover the difference
- **Then** 402 `INSUFFICIENT_FUNDS`, the booking is unchanged, and the new flight's seats are released

### AC-06 New flight sold out
- **Then** 409 `SOLD_OUT` and the booking is unchanged

### AC-07 Change window
- **Then** at exactly 24h before departure the change succeeds
- **And** at 23h59m59s it returns 422 `MODIFICATION_WINDOW_CLOSED`

### AC-08 Different route
- **When** the new flight's route differs
- **Then** 422 `VALIDATION_ERROR` on `new_item_id`

### AC-09 Infant ages out on the new date
- **Given** an infant whose 2nd birthday falls between the old and the new date
- **Then** 422 `VALIDATION_ERROR` on the passenger type

### AC-10 Not the agent's booking
- **Then** 404 `BOOKING_NOT_FOUND`, and the owner's booking is untouched

### AC-11 Cancelled or hotel booking
- **Then** 409 `ALREADY_CANCELLED` for a cancelled booking and 422 `MODIFICATION_NOT_SUPPORTED` for a hotel

### AC-12 Retry is safe
- **When** the identical change request is sent twice
- **Then** both return 200, the wallet is debited once, `modification_count` is 1

### AC-13 Cancel after a change
- **Given** a booking moved to a later flight with a higher fare
- **When** the agent cancels more than 72h before the **new** departure
- **Then** the refund is 100% of the **new** total

### AC-14 Supplier failure during the change
- **Given** the supplier returns 500 for the new flight
- **Then** 502 `SUPPLIER_ERROR` and the booking is unchanged

## Out of scope
- Hotel date changes (needs re-pricing per night and room inventory per date)
- Changing passengers or the route
- Change fees (the policy here charges only the fare difference)
- Two simultaneous changes to the same booking: money is still protected by the wallet
  reference, but the seat bookkeeping would need a row lock on the booking (next step)

## Test mapping

| Scenario | Tests |
|---|---|
| AC-01..AC-14 | `tests/api/test_booking_modification.py` (black box, real services) |
| R3, R5-R11 | `tests/unit/test_modification_logic.py` (mocked supplier and wallet) |
| response shape | `tests/contract/schemas/booking_modification.json` |
| portal flow (preview, charge, refund, invalid dates) | `tests/ui/test_change_travel_date.py` |
