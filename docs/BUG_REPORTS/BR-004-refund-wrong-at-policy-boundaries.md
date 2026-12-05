# BR-004: Refund percentage wrong at exactly 72 h and exactly 24 h before departure

| Field | Value |
|---|---|
| Severity / Priority | High / P2 |
| Component | booking-service, refund policy (`refund-preview` and `cancel`) |
| Build | `BUG_MODE=true` (seeded BUG-02) |
| Found by | `tests/edge/test_refund_boundaries.py` (exactly-72h and exactly-24h cases) |

## Summary
Policy: 100% if **more than** 72 h before departure, 50% from 24 h to 72 h **inclusive**, 0%
under 24 h. At exactly 72 h the system refunds 100% instead of 50%, and at exactly 24 h it
refunds 0% instead of 50%.

## Steps
1. Book a flight costing 8,000.
2. `GET /bookings/{id}/refund-preview` with `X-Mock-Now` = departure minus exactly 72 h.
3. Repeat at departure minus exactly 24 h.

## Expected
50% (4,000) at both instants.

## Actual
```
preview at exactly 72h -> refund_percentage 100, refund_amount 8000.0  rid=6be6d0b80e1e4a8c
preview at exactly 24h -> refund_percentage 0,   refund_amount 0.0     rid=d5b95ea6f0034791
```
72 h + 1 s, 72 h - 1 s, 24 h + 1 s and 23:59:59 are all correct. Only the exact boundaries are
wrong.

## Impact
Over-refunds at the 72 h boundary (revenue loss) and under-refunds at the 24 h boundary
(customer disputes, chargebacks). Cancellations cluster around these deadlines because agents
cancel "just before the cut-off".

## Notes for the developer
The comparisons at the edges are inverted (`>=` vs `>`). The policy text and the code should
come from one definition; the unit tests in `tests/unit/test_policy.py` pin every boundary down
to the microsecond.

## Guarded by
`test_refund_preview_at_boundary[exactly-72h|exactly-24h]` and
`test_cancellation_refund_at_boundary[...]`; Postman folder 07.
