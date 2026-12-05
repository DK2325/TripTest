# Bug reports

Five reports written as they would be filed against the seeded bugs (`BUG_MODE=true`). The
evidence is real output from that build: request ids match `X-Request-ID` in the service logs.

| Report | Bug | Severity | Priority |
|---|---|---|---|
| [BR-001](BR-001-retry-double-charges-wallet.md) | Retried booking creates a second booking and charges the wallet twice | Critical | P1 |
| [BR-002](BR-002-idor-other-agents-booking.md) | Any agent can read another agency's booking, including passport numbers | Critical | P1 |
| [BR-003](BR-003-last-seat-oversold.md) | Concurrent bookings oversell the last seat | Critical | P1 |
| [BR-004](BR-004-refund-wrong-at-policy-boundaries.md) | Refund wrong at exactly 72 h and exactly 24 h | High | P2 |
| [BR-005](BR-005-red-eye-arrival-date.md) | Overnight flights show an arrival before the departure | High | P2 |

**Severity** is impact (data, money, safety). **Priority** is urgency to fix, set with the
product owner. Template: summary, environment, preconditions, steps, expected, actual,
evidence, impact, notes for the developer, and the test that guards it.
