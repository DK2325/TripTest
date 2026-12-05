# Demo script: TripTest in three minutes

A walkthrough for an interview screen-share. The one idea to land: **this framework proves
it finds bugs**, and the demo shows that live instead of claiming it. Timings come from
rehearsal on a laptop: switching to the bug build takes about 18 s, and the race test takes 5 s.

## Before the call (5 minutes)

```bash
make up && make seed                       # clean build, demo data (portal: riya@skyways.example.com / Travel@123)
python -m pytest -m smoke -n auto          # warm everything up; 9 passed
```

Open these tabs, in this order:
1. The GitHub repo README, scrolled to the diagram.
2. `tests/edge/test_concurrency.py` in the editor.
3. A terminal in the repo with the virtualenv active.
4. Bug hunt run: <https://github.com/DK2325/TripTest/actions/runs/47530788406>.
5. `docs/PERFORMANCE_REPORT.md` (spike section).

## The walkthrough

### 0:00-0:20 What it is
> "TripTest is a B2B travel-booking system I built in order to test it: three microservices,
> a React portal and MySQL. Agents book flights and hotels from a prepaid wallet. The
> framework is the product: 514 pytest tests from unit up to UI, plus Postman, JMeter and CI."

*Show:* the README diagram. Point at the supplier-service: "this is a mock supplier I can make
slow, broken or re-price on demand."

### 0:20-0:50 How the tests stay honest
> "Every test creates its own agent and its own flights on a random route, so the suite
> runs in parallel on a dirty database. Time is a request header, so I can test the refund
> boundary at exactly 72 hours, to the second. And I seeded ten realistic bugs behind a flag
> to prove the suite catches them."

*Show:* the README results table: **10/10 caught**, with all bugs on and with each bug alone.

### 0:50-1:50 Live: the oversold last seat
*Show:* `test_concurrency.py`: the `Barrier`.
> "One seat, six agents. The barrier releases all six requests at the same instant. Without
> it the threads drift apart and a race test passes by luck."

```bash
python -m pytest tests/edge/test_concurrency.py -q     # 3 passed
make up-bugs BUGS=BUG-07                                # ~18 s: talk while it restarts
python -m pytest --bug BUG-07 -q                        # 2 failed
```
> "BUG-07 is a read-check-write in the supplier's reserve. The failure says exactly what
> happened:"

`AssertionError: oversold the last seat: [201, 201, 201, 201, 201, 201]`

> "Six confirmed bookings, six charged wallets, one seat. That is five passengers denied
> boarding."

```bash
make up                                                 # back to clean while you talk
```

### 1:50-2:20 Proof at scale, in CI
*Show:* the Bug hunt run.
> "Same thing in GitHub Actions: all ten bugs on, 54 tests fail, and the verdict step reads
> the `catches` markers and requires 10 out of 10. Then it switches each bug on alone,
> because one bug can hide another: pagination dropping the last result hides the
> time-zone bug."

### 2:20-2:45 Performance, briefly
*Show:* the spike table.
> "JMeter: 34 requests a second at p95 56 ms with 20 agents. In a spike to 65 agents the
> stack queues instead of failing: zero errors, latency up 24x, and it recovers within
> 15 seconds. With the supplier one second slower, a booking costs two seconds, because quote and
> reserve are sequential. That is the first thing I'd fix."

### 2:45-3:00 Close
> "There's also a TDD feature with red, green and refactor commits, a Selenium page-object
> suite, a Postman collection, and an AI tool that drafts test cases from acceptance
> criteria. I reviewed its output and two of its cases were wrong, which is why it only
> produces drafts. Happy to go deeper on any of it."

## If something breaks live

| Problem | Fallback |
|---|---|
| Docker slow or down | Show `docs/screenshots/allure-bug-failure.png` and the GitHub Bug hunt run instead of the live race |
| `make` missing on the machine | PowerShell: `$env:BUG_MODE="true"; $env:BUGS="BUG-07"; docker compose up -d --wait`, and afterwards `Remove-Item Env:BUG_MODE, Env:BUGS; docker compose up -d --wait` |
| The race test passes on the bug build | The stack did not restart: `curl localhost:8001/health` must say `"bug_mode": true` |

## Likely follow-ups, and where the answers are

| Question | Open |
|---|---|
| "How do you keep UI tests stable?" | `docs/INTERVIEW_PREP.md` Q11-12, `tests/ui/driver.py` |
| "Show me TDD" | `git log --oneline` (acceptance, red, green, refactor), `docs/acceptance/booking_modification.md` |
| "How do you test refunds at the boundary?" | `tests/edge/test_refund_boundaries.py`, `X-Mock-Now` |
| "What would you mock vs. fake?" | `tests/unit/conftest.py`, `tests/unit/fakes.py` |
| "Why no Pact?" | `docs/DECISIONS.md` D20 |
| "Walk me through a bug report" | `docs/BUG_REPORTS/BR-003-last-seat-oversold.md` (the same bug as the demo) |
