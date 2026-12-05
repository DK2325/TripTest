# Performance (JMeter)

One plan, `triptest.jmx`, driven by `-J` properties so the same journey serves every scenario.

**Journey per virtual agent:** log in once (Once Only Controller), then loop: search flights
on a route from `data/routes.csv` on a random date 4-45 days out, search hotels, and in 25% of
iterations (Throughput Controller) book the cheapest flight with a fresh `Idempotency-Key`, read
the booking back and cancel it. Cancelling returns the seat and the money, so the run can go on
indefinitely without exhausting inventory. Think time is 300-700 ms per request.

The steady and spike thread groups run the same Test Fragment through Module Controllers. A
setUp thread group sets the supplier's behaviour (`supplier_mode`) and a tearDown group resets
it, so the slow-supplier run cannot leak into the next one.

| Scenario | Shape | SLA (p95 / errors) |
|---|---|---|
| `smoke` | 2 agents, 20 s | 1.5 s / 0% |
| `load` | 20 agents, 30 s ramp, 2 min | 800 ms / 1% |
| `spike` | 5 agents for 2 min, +60 within 2 s at 45 s for 30 s | 2.5 s / 2% |
| `soak` | 10 agents, 10 min | 800 ms / 0.5% |
| `slow_supplier` | load shape, supplier +1 s per call | 3 s / 1% |

## Run

Needs Java 17+ and JMeter 5.6.3 (unzipped into `performance/.jmeter/`, or `JMETER_HOME`).

```bash
# one-time: download and verify
mkdir -p performance/.jmeter && cd performance/.jmeter
curl -LO https://archive.apache.org/dist/jmeter/binaries/apache-jmeter-5.6.3.zip
curl -LO https://archive.apache.org/dist/jmeter/binaries/apache-jmeter-5.6.3.zip.sha512
sha512sum -c <(echo "$(cut -d' ' -f1 apache-jmeter-5.6.3.zip.sha512)  apache-jmeter-5.6.3.zip")
unzip apache-jmeter-5.6.3.zip && cd ../..

make up
python performance/run_jmeter.py load        # or smoke | spike | soak | slow_supplier
python performance/timeline.py spike         # latency and throughput per 15 s window
```

### Workers and CPU

Each service runs one uvicorn worker unless `BOOKING_WORKERS`, `WALLET_WORKERS` or
`SUPPLIER_WORKERS` say otherwise. `--stats` samples `docker stats` during the run, and
`--label` keeps runs apart, so a worker comparison looks like this:

```bash
python performance/run_jmeter.py spike --stats --label w1
BOOKING_WORKERS=4 WALLET_WORKERS=4 SUPPLIER_WORKERS=4 docker compose up -d --wait
python performance/run_jmeter.py spike --stats --label w4
python performance/timeline.py spike-w1 && python performance/timeline.py spike-w4
```

The supplier's failure injection lives in process memory, so with more than one supplier
worker the control endpoint refuses every mode except `normal` (`409
BEHAVIOUR_NEEDS_ONE_WORKER`). Keep `SUPPLIER_WORKERS=1` for `slow_supplier` and for the
pytest suites. The Performance workflow takes the worker count as an input.

Results go to `performance/results/<scenario>/` (git-ignored): `results.jtl`, the HTML
dashboard in `dashboard/index.html`, `jmeter.log`, `summary.json` and, with `--stats`,
`docker_stats.csv`. `run_jmeter.py` exits 1 when the scenario's SLA is breached. Findings: [docs/PERFORMANCE_REPORT.md](../docs/PERFORMANCE_REPORT.md).

Open the plan in the GUI to edit it (`jmeter -t performance/triptest.jmx`); never load-test from
the GUI.
