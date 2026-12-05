"""Run a JMeter scenario in non-GUI mode, build the HTML dashboard and check the SLA.

    python performance/run_jmeter.py load            # 20 agents, 2 minutes
    python performance/run_jmeter.py spike           # 5 agents, +60 for 30 s in the middle
    python performance/run_jmeter.py soak            # 10 agents, 10 minutes
    python performance/run_jmeter.py slow_supplier   # load profile, supplier adds 1 s per call
    python performance/run_jmeter.py smoke           # 2 agents, 20 s: checks the plan works
    python performance/run_jmeter.py spike --stats --label w4   # sample docker stats too,
                                                     # results in results/spike-w4/

Output in performance/results/<scenario>/: results.jtl, dashboard/index.html, jmeter.log,
summary.json, and with --stats docker_stats.csv (CPU and memory per container every ~2 s)
plus the services' uvicorn worker counts in summary.json. Exit code 1 when the scenario's SLA
is breached, so CI can gate on it.
JMeter is found through JMETER_HOME, else performance/.jmeter/apache-jmeter-5.6.3.
"""

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import docker_stats

HERE = Path(__file__).resolve().parent
PLAN = HERE / "triptest.jmx"
DEFAULT_HOME = HERE / ".jmeter" / "apache-jmeter-5.6.3"


@dataclass(frozen=True)
class Sla:
    p95_ms: float
    max_error_pct: float


@dataclass(frozen=True)
class Scenario:
    description: str
    properties: dict[str, str | int | float]
    sla: Sla
    labels: dict[str, Sla] = field(default_factory=dict)  # per-sampler overrides


SCENARIOS: dict[str, Scenario] = {
    "smoke": Scenario(
        "2 agents for 20 s: proves the plan runs end to end",
        {"threads": 2, "rampup": 1, "duration": 20},
        Sla(p95_ms=1500, max_error_pct=0),
    ),
    "load": Scenario(
        "20 concurrent agents, 30 s ramp-up, 2 minutes steady",
        {"threads": 20, "rampup": 30, "duration": 120},
        Sla(p95_ms=800, max_error_pct=1),
    ),
    "spike": Scenario(
        "5 agents baseline for 2 minutes; 60 more arrive within 2 s at 45 s and stay 30 s",
        {
            "threads": 5,
            "rampup": 5,
            "duration": 120,
            "spike_threads": 60,
            "spike_ramp": 2,
            "spike_delay": 45,
            "spike_duration": 30,
        },
        Sla(p95_ms=2500, max_error_pct=2),
    ),
    "soak": Scenario(
        "10 agents for 10 minutes: latency drift, leaks, connection exhaustion",
        {"threads": 10, "rampup": 20, "duration": 600},
        Sla(p95_ms=800, max_error_pct=0.5),
    ),
    "slow_supplier": Scenario(
        "load profile while every supplier call takes 1 s longer",
        {"threads": 20, "rampup": 30, "duration": 120, "supplier_mode": "slow",
         "supplier_delay": 1.0},
        Sla(p95_ms=3000, max_error_pct=1),
    ),
}  # fmt: skip


def jmeter_executable() -> Path:
    home = Path(os.environ.get("JMETER_HOME", DEFAULT_HOME))
    name = "jmeter.bat" if platform.system() == "Windows" else "jmeter"
    executable = home / "bin" / name
    if not executable.exists():
        sys.exit(
            f"JMeter not found at {executable}. Download apache-jmeter-5.6.3 into "
            f"{DEFAULT_HOME.parent} or set JMETER_HOME (see performance/README.md)."
        )
    return executable


def run(name: str, scenario: Scenario, overrides: dict[str, str], stats: bool = False) -> Path:
    out = HERE / "results" / name
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    props = {**scenario.properties, "data_dir": str(HERE / "data"), **overrides}
    command = [
        str(jmeter_executable()),
        "-n",
        "-t", str(PLAN),
        "-l", str(out / "results.jtl"),
        "-j", str(out / "jmeter.log"),
        "-e", "-o", str(out / "dashboard"),
        *[f"-J{key}={value}" for key, value in props.items()],
    ]  # fmt: skip
    print(f"[{name}] {scenario.description}", flush=True)
    if not stats:
        subprocess.run(command, check=True)
        return out
    with docker_stats.StatsSampler(out / "docker_stats.csv"):
        subprocess.run(command, check=True)
    return out


def summarise(out: Path) -> dict[str, dict[str, float]]:
    stats = json.loads((out / "dashboard" / "statistics.json").read_text(encoding="utf-8"))
    keep = {
        "samples": "sampleCount",
        "errors": "errorCount",
        "error_pct": "errorPct",
        "mean_ms": "meanResTime",
        "median_ms": "medianResTime",
        "p90_ms": "pct1ResTime",
        "p95_ms": "pct2ResTime",
        "p99_ms": "pct3ResTime",
        "max_ms": "maxResTime",
        "throughput_per_s": "throughput",
    }
    return {
        label: {ours: round(float(row[theirs]), 2) for ours, theirs in keep.items()}
        for label, row in stats.items()
    }


def check_sla(summary: dict[str, dict[str, float]], scenario: Scenario) -> list[str]:
    total = summary["Total"]
    breaches = []
    if total["p95_ms"] > scenario.sla.p95_ms:
        breaches.append(f"p95 {total['p95_ms']} ms > {scenario.sla.p95_ms} ms")
    if total["error_pct"] > scenario.sla.max_error_pct:
        breaches.append(f"errors {total['error_pct']}% > {scenario.sla.max_error_pct}%")
    return breaches


def print_table(summary: dict[str, dict[str, float]]) -> None:
    header = (
        f"{'label':32} {'n':>6} {'err%':>6} {'p50':>7} {'p90':>7} {'p95':>7} {'p99':>7} {'rps':>7}"
    )
    print(header)
    print("-" * len(header))
    for label, row in sorted(summary.items(), key=lambda item: item[0] == "Total"):
        print(
            f"{label[:32]:32} {row['samples']:>6.0f} {row['error_pct']:>6.2f} "
            f"{row['median_ms']:>7.0f} {row['p90_ms']:>7.0f} {row['p95_ms']:>7.0f} "
            f"{row['p99_ms']:>7.0f} {row['throughput_per_s']:>7.2f}"
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("scenario", choices=sorted(SCENARIOS))
    parser.add_argument("-J", dest="overrides", action="append", default=[], metavar="KEY=VALUE",
                        help="override a plan property, e.g. -J duration=60")  # fmt: skip
    parser.add_argument("--stats", action="store_true",
                        help="sample docker stats during the run (docker_stats.csv)")  # fmt: skip
    parser.add_argument("--label", help="results go to results/<scenario>-<label>")
    args = parser.parse_args()
    scenario = SCENARIOS[args.scenario]
    overrides = dict(item.split("=", 1) for item in args.overrides)

    name = f"{args.scenario}-{args.label}" if args.label else args.scenario
    workers = docker_stats.worker_counts() if args.stats else {}
    out = run(name, scenario, overrides, stats=args.stats)
    summary = summarise(out)
    breaches = check_sla(summary, scenario)
    result = {
        "scenario": args.scenario,
        "description": scenario.description,
        "properties": {**scenario.properties, **overrides},
        "sla": {"p95_ms": scenario.sla.p95_ms, "max_error_pct": scenario.sla.max_error_pct},
        "sla_breaches": breaches,
        "statistics": summary,
    }
    if args.stats:
        result["workers"] = workers
        result["containers"] = docker_stats.summarise(out / "docker_stats.csv")
    (out / "summary.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print()
    print_table(summary)
    if args.stats:
        print(f"\nuvicorn workers: {workers}")
        for service, row in result["containers"].items():
            cpu = f"CPU mean {row['cpu_mean_pct']:>6.1f}%  max {row['cpu_max_pct']:>6.1f}%"
            print(f"{service:18} {cpu}")
    print(f"\nDashboard: {out / 'dashboard' / 'index.html'}")
    print("SLA: " + ("PASS" if not breaches else "BREACHED - " + "; ".join(breaches)))
    return 1 if breaches else 0


if __name__ == "__main__":
    sys.exit(main())
