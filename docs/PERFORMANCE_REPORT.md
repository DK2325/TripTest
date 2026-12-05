# Performance report

JMeter 5.6.3, non-GUI, plan `performance/triptest.jmx`, runner `performance/run_jmeter.py`.
Every number below comes from those runs (`performance/results/<scenario>/summary.json` and
`results.jtl`). Re-run with `python performance/run_jmeter.py <scenario>`.

## Environment and caveats

- One Windows 11 laptop (12 logical CPUs, 7.4 GB RAM given to Docker) runs **both** the load
  generator and the whole stack: MySQL 8.4 and the three FastAPI services (one uvicorn
  worker each unless stated, sync endpoints on the default thread pool) in docker-compose.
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
| spike, 4 workers per service | same | 4,270 | 35.6 req/s avg, 114 at peak | 71 ms | 93 ms | 0.00% | pass |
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
3. **Bottleneck: one Python process per service.** First stated here as a hypothesis, because
   CPU was not sampled in this run. It has since been tested and **confirmed**: see
   [Spike with 1 vs 4 workers](#spike-with-1-vs-4-uvicorn-workers-hypothesis-test) below.

## Spike with 1 vs 4 uvicorn workers (hypothesis test)

**Hypothesis** (from the spike above): the stack tops out at about 75 req/s because each
service is a single uvicorn process, not because of MySQL or booking-specific database work.
If that is true, then during the spike (a) the busiest service process should sit at its
single-process CPU ceiling while MySQL and the machine have room, and (b) more worker
processes should raise throughput and cut latency.

**Method.** The same `spike` scenario, same laptop, same seed data, with `docker stats`
sampled every ~2 s (`run_jmeter.py spike --stats --label <run>`). Worker counts are set by
`BOOKING_WORKERS`, `WALLET_WORKERS` and `SUPPLIER_WORKERS` (default 1). The runs alternated
1, 4, 1, 4 workers per service, so drift on the machine shows up as a difference between
repeats, then one extra run scaled booking-service alone. Rows are the two 15-second
windows at the spike's peak (65 agents); CPU is docker's figure, 100% = one core.

| Workers (booking / supplier / wallet) | Run | Peak req/s | Peak p50 ms | Peak p95 ms | booking CPU | supplier CPU | wallet CPU | MySQL CPU |
|---|---|---|---|---|---|---|---|---|
| 1 / 1 / 1 | a | 69.1, 69.6 | 363, 362 | 854, 773 | 132%, 135% | 53%, 59% | 19%, 19% | 23%, 23% |
| 1 / 1 / 1 | b | 72.3, 66.3 | 338, 406 | 776, 898 | 136%, 137% | 58%, 55% | 17%, 20% | 21%, 24% |
| 4 / 1 / 1 | - | 98.9, 98.9 | 98, 113 | 291, 324 | 148%, 170% | 108%, 142% | 23%, 42% | 39%, 44% |
| 4 / 4 / 4 | a | 113.5, 115.3 | 28, 27 | 100, 101 | 148%, 145% | 92%, 93% | 32%, 32% | 39%, 38% |
| 4 / 4 / 4 | b | 111.9, 113.0 | 32, 32 | 127, 114 | 151%, 144% | 105%, 102% | 34%, 29% | 39%, 39% |

Whole runs: 1 worker 2,907 and 2,914 samples, p95 756 and 781 ms; 4 workers 4,270 and 4,214
samples, p95 93 and 110 ms. Before and after the spike (5 agents) every configuration
measures the same: about 9.5 req/s at p50 13-15 ms. The 1-worker runs reproduce the original
spike above within about 10% (69 vs 75 req/s at the peak).

**Result: confirmed, and sharpened.**
1. **With one worker, booking-service is pinned at its process ceiling.** It runs at
   132-137% in every peak window of both 1-worker runs, while MySQL stays at 21-24% and the
   machine has 12 cores. One CPython process executes Python one thread at a time (the GIL);
   the share above 100% is work done outside the GIL (socket I/O, the C HTTP parser). MySQL
   is not the bottleneck.
2. **Not the thread pool either.** At the peak, about 69 req/s at a mean of about 0.44 s
   (from the closed-model law, 65 agents / (0.5 s think + R) = 69 req/s) puts about 30
   requests in flight (Little's law), below the 40 threads of the default pool. The process
   runs out of CPU before it runs out of threads.
3. **Four workers remove the queue.** Peak throughput rises 63% (about 69 to 113 req/s),
   p50 falls from about 370 ms to 30 ms, close to the 13 ms baseline, and p95 from about
   830 ms to about 110 ms. Both repeats agree within a few percent.
4. **The bottleneck moves.** Scaling booking-service alone gets to 99 req/s at p50 about
   105 ms, and the single supplier process climbs to 108-142%, the same ceiling. Every
   search and booking passes through the supplier, so it saturates next. With all three
   scaled no process is pinned.
5. **The 4-worker ceiling was not reached.** With 65 agents and 300-700 ms think time the
   most the scenario can generate is about 65 / 0.53 s = 122 req/s; it produced 113. From
   here the load generator, not the stack, is the limit. Finding the new ceiling needs
   more agents (and ideally a separate load-generator machine).

**Costs.** Memory per service went from about 66-86 MiB to 250-285 MiB with four workers
(about 220 MiB to 790 MiB for the three services). Each process has its own SQLAlchemy pool
(20 + 30 overflow), so 4 workers x 3 services could in theory open 600 connections against
MySQL's `max_connections` of 400; peak connections were not sampled. Why the default stays
at one worker is recorded in [DECISIONS.md D31](DECISIONS.md).

**One error in the first 1-worker run.** A flight search at the peak returned `502 Bad
Gateway` (booking-service's answer when a supplier call fails), 1 of 2,907 requests. The
containers were recreated for the next run before their logs were saved, so the supplier-side
cause is unknown. None of the other four runs, including the second 1-worker run, had an
error. Lesson for the next run: save `docker compose logs` with the results.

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
| 1 | Run the services with several uvicorn workers in production (booking-service and supplier-service first), with pool sizes that fit MySQL's connection limit | **measured**: 4 workers took the spike from about 69 to 113 req/s and p50 from about 370 to 30 ms | High |
| 2 | Circuit-breaker plus fail-fast on the supplier client | bounded latency when the supplier degrades instead of 2 x timeout per booking | High |
| 3 | Short-TTL cache for search results | most traffic is search; isolates search from supplier latency | Medium |
| 4 | Add an SLA gate to CI for the `load` scenario on a dedicated runner | catch latency regressions before release | Medium |
| 5 | A multi-hour soak on production-like hardware | slow leaks, log growth, table growth | Low |
| 6 | Re-run the spike with 4 workers and more agents, from a separate load-generator machine, sampling MySQL `Threads_connected` | find the new ceiling, which 65 agents could not reach | Medium |
