# Performance report

JMeter 5.6.3, non-GUI, plan `performance/triptest.jmx`, runner `performance/run_jmeter.py`.
Every number below comes from those runs (`performance/results/<scenario>/summary.json` and
`results.jtl`). Re-run with `python performance/run_jmeter.py <scenario>`.

## Environment and caveats

- One Windows 11 laptop (12 logical CPUs, 7.4 GB RAM given to Docker) runs **both** the load
  generator and the whole stack: MySQL 8.4 and the three FastAPI services (one uvicorn
  worker each, sync endpoints on the default thread pool) in docker-compose.
- Load generator and system share CPU, so absolute numbers are pessimistic for the system and
  only comparable with each other. The shapes (where latency bends, what recovers) are the
  useful findings, not the raw req/s.
- Workload is a closed model: a fixed number of agents with 300-700 ms think time per request.

**Journey per agent**: log in once, then loop: flight search, hotel search, and in 25% of
iterations book the cheapest flight, read the booking back and cancel it. A booking makes
two supplier calls (quote, reserve) and one wallet call; a cancel makes a wallet refund and a
supplier release.

## Results summary

| Scenario | Shape | Samples | Throughput | p90 | p95 | Errors | SLA |
|---|---|---|---|---|---|---|---|
| load | 20 agents, 2 min | 4,027 | 33.5 req/s | 47 ms | 56 ms | 0.00% | pass (p95 < 800 ms, < 1%) |
| spike | 5 agents, +60 for 30 s | 3,105 | 25.9 req/s avg, 75 at peak | 515 ms | 634 ms | 0.00% | pass (p95 < 2.5 s, < 2%) |
| soak | 10 agents, 10 min | 11,372 | 19.0 req/s | 43 ms | 48 ms | 0.00% | pass (p95 < 800 ms, < 0.5%) |
| slow supplier | 20 agents, supplier +1 s | 1,498 | 12.3 req/s | 1,024 ms | 2,049 ms | 0.00% | pass (p95 < 3 s, < 1%) |

## Load: 20 concurrent agents, 2 minutes

| Endpoint | Samples | p50 ms | p90 ms | p95 ms | p99 ms | req/s | Errors |
|---|---|---|---|---|---|---|---|
| GET /flights/search | 1,465 | 14 | 24 | 29 | 46 | 12.33 | 0% |
| GET /hotels/search | 1,456 | 14 | 25 | 29 | 44 | 12.34 | 0% |
| POST /bookings | 363 | 53 | 73 | 80 | 108 | 3.11 | 0% |
| GET /bookings/{id} | 361 | 10 | 20 | 28 | 40 | 3.11 | 0% |
| POST /bookings/{id}/cancel | 360 | 39 | 59 | 68 | 84 | 3.10 | 0% |
| **Total** | **4,027** | **15** | **47** | **56** | **77** | **33.54** | **0%** |

Booking is the slowest call (p95 80 ms) because it is three sequential service calls plus
two transactions. It is still an order of magnitude inside the SLA.

## Spike: 5 agents, 60 more arrive within 2 seconds

Whole-run aggregates hide the spike, so this is the per-15-second view
(`python performance/timeline.py spike`):

| t (s) | Agents | req/s | p50 ms | p95 ms | Errors |
|---|---|---|---|---|---|
| 0 | 5 | 8.5 | 13 | 46 | 0 |
| 15 | 5 | 9.7 | 13 | 47 | 0 |
| 30 | 26 (spike starting) | 10.5 | 13 | 46 | 0 |
| **45** | **65** | **77.1** | **316** | **697** | **0** |
| **60** | **65** | **72.9** | **314** | **691** | **0** |
| 75 | 5 | 9.7 | 12 | 47 | 0 |
| 90 | 5 | 9.5 | 12 | 46 | 0 |
| 105 | 5 | 8.9 | 13 | 51 | 0 |

Per endpoint over the whole run: bookings p90 866 ms / p95 932 ms, searches p95 about 510 ms.

**Findings**
1. **Saturation, not failure.** Agents went up 13x but throughput only about 8x (9.5 to 75
   req/s), and median latency went up 24x. Requests queue rather than fail: 0 errors, no
   timeouts. On this hardware the stack tops out at about **75 req/s**.
2. **Immediate recovery.** The window after the spike is back at baseline (p50 12 ms), so
   there is no backlog, no exhausted connection pool and no retry storm.
3. **Likely bottleneck: concurrency per process.** Each service runs one uvicorn worker with
   sync handlers on a thread pool, and every booking holds a thread across three downstream
   HTTP calls. Searches, which hit only the supplier, slowed as much as bookings, which points
   at request handling rather than booking-specific database work. This is a hypothesis:
   container CPU and MySQL were not sampled during the spike. Next run: capture `docker stats`
   alongside, try 2-4 uvicorn workers, and compare against this baseline.

## Soak: 10 agents for 10 minutes

| Minute | 0 | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 |
|---|---|---|---|---|---|---|---|---|---|---|
| req/s | 16.5* | 19.1 | 19.3 | 19.2 | 18.9 | 19.3 | 19.3 | 19.5 | 19.4 | 19.2 |
| p95 ms | 47 | 47 | 48 | 49 | 48 | 50 | 50 | 48 | 47 | 47 |

\* ramp-up minute.

| Endpoint | Samples | p50 ms | p90 ms | p95 ms | p99 ms | Errors |
|---|---|---|---|---|---|---|
| GET /flights/search | 4,135 | 12 | 18 | 20 | 27 | 0% |
| POST /bookings | 1,032 | 48 | 59 | 65 | 83 | 0% |
| POST /bookings/{id}/cancel | 1,030 | 37 | 46 | 50 | 65 | 0% |
| **Total** | **11,372** | **13** | **43** | **48** | **60** | **0%** |

**Findings**: no latency drift (p95 stayed between 47 and 50 ms across ten minutes) and
memory was flat afterwards (booking-service 73 MiB, supplier-service 56 MiB, wallet-service 54
MiB). 1,032 bookings and about 2,000 ledger rows were written; with each booking cancelled, the
seats and money returned and inventory never ran out. Ten minutes is a short soak: it rules out
fast leaks and connection exhaustion, not slow growth over hours.

## Slow supplier: every supplier call takes 1 s longer

| Endpoint | p50 ms | p90 ms | p95 ms | req/s | Errors |
|---|---|---|---|---|---|
| GET /flights/search | 1,014 | 1,018 | 1,021 | 4.55 | 0% |
| GET /hotels/search | 1,013 | 1,018 | 1,021 | 4.56 | 0% |
| POST /bookings | 2,050 | 2,058 | 2,062 | 1.16 | 0% |
| GET /bookings/{id} | 9 | 14 | 16 | 1.18 | 0% |
| POST /bookings/{id}/cancel | 37 | 43 | 44 | 1.19 | 0% |
| **Total** | **1,013** | **1,024** | **2,049** | **12.29** | **0%** |

**Findings**
1. **Latency adds up per supplier call.** Booking makes two sequential supplier calls (quote,
   then reserve), so +1 s per call became +2 s per booking. Reads that never touch the supplier
   (`GET /bookings/{id}`) stayed at 9 ms, so the slowness did not spread.
2. **Throughput fell 63% (33.5 to 12.3 req/s)** with the same 20 agents, because each agent
   spends longer waiting. In an open model (users keep arriving) this would turn into
   queueing like the spike above.
3. **Headroom against the timeout is thin.** The supplier timeout is 3 s per call. At +1 s
   there are no errors, but at about +3 s every booking fails with `SUPPLIER_TIMEOUT` (that path
   is covered functionally by `tests/edge/test_supplier_failures.py`). Options: a
   circuit-breaker to fail fast while the supplier is degraded, and caching search results for
   a short time so only quote and reserve need the live supplier.
4. Cancel stayed fast because release is not subject to the injected delay in the mock. A real
   supplier would slow cancellations too.

## Recommendations

| # | Recommendation | Expected effect | Priority |
|---|---|---|---|
| 1 | Run booking-service with 2-4 uvicorn workers (or move supplier and wallet calls to an async client) | raise the about 75 req/s ceiling seen in the spike | High |
| 2 | Circuit-breaker plus fail-fast on the supplier client | bounded latency when the supplier degrades instead of 2 x timeout per booking | High |
| 3 | Short-TTL cache for search results | most traffic is search; isolates search from supplier latency | Medium |
| 4 | Add an SLA gate to CI for the `load` scenario on a dedicated runner | catch latency regressions before release | Medium |
| 5 | A multi-hour soak on production-like hardware | slow leaks, log growth, table growth | Low |
