"""Per-window view of a JMeter run: how latency and throughput moved over time.

The dashboard's statistics.json aggregates the whole run, which hides a spike or a slow
drift. This prints one row per window (default 15 s) from results.jtl:

    python performance/timeline.py spike
    python performance/timeline.py soak --window 60
    python performance/timeline.py spike-w4          # a run saved with --label w4

When the run was sampled with `run_jmeter.py --stats`, each row also shows the mean CPU of
every container in that window (100% = one core).
"""

import argparse
import csv
from dataclasses import dataclass
from pathlib import Path
from statistics import mean, quantiles

import docker_stats

HERE = Path(__file__).resolve().parent
EXCLUDED = {"Set supplier mode", "Clear supplier behaviour"}  # setUp/tearDown, not load


@dataclass
class Window:
    start_s: int
    elapsed: list[int]
    errors: int
    threads: int


def percentile(values: list[int], pct: int) -> float:
    if len(values) < 2:
        return float(values[0]) if values else 0.0
    return quantiles(values, n=100, method="inclusive")[pct - 1]


def run_start(jtl: Path) -> int:
    with jtl.open(encoding="utf-8", newline="") as handle:
        return min(int(row["timeStamp"]) for row in csv.DictReader(handle)
                   if row["label"] not in EXCLUDED)  # fmt: skip


def cpu_windows(stats: Path, start: int, width: int) -> dict[int, dict[str, float]]:
    """window index -> service -> mean CPU % of the samples taken in that window"""
    samples: dict[int, dict[str, list[float]]] = {}
    for row in docker_stats.load(stats):
        index = (int(row["epoch_ms"]) - start) // 1000 // width
        samples.setdefault(index, {}).setdefault(row["service"], []).append(float(row["cpu_pct"]))
    return {
        index: {service: mean(values) for service, values in by_service.items()}
        for index, by_service in samples.items()
    }


def load_windows(jtl: Path, width: int) -> list[Window]:
    with jtl.open(encoding="utf-8", newline="") as handle:
        rows = [row for row in csv.DictReader(handle) if row["label"] not in EXCLUDED]
    start = min(int(row["timeStamp"]) for row in rows)
    windows: dict[int, Window] = {}
    for row in rows:
        index = (int(row["timeStamp"]) - start) // 1000 // width
        window = windows.setdefault(index, Window(index * width, [], 0, 0))
        window.elapsed.append(int(row["elapsed"]))
        window.errors += row["success"] != "true"
        window.threads = max(window.threads, int(row["allThreads"]))
    return [windows[i] for i in sorted(windows)]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("scenario")
    parser.add_argument("--window", type=int, default=15, help="seconds per row")
    args = parser.parse_args()
    results = HERE / "results" / args.scenario
    jtl = results / "results.jtl"
    stats = results / "docker_stats.csv"
    cpu = cpu_windows(stats, run_start(jtl), args.window) if stats.exists() else {}
    services = docker_stats.SERVICES if cpu else ()
    print(
        f"{'t (s)':>6} {'threads':>8} {'samples':>8} {'req/s':>7} {'p50':>6} {'p95':>6} {'err':>5}"
        + "".join(f" {name.split('-')[0] + ' cpu':>13}" for name in services)
    )
    for window in load_windows(jtl, args.window):
        n = len(window.elapsed)
        usage = cpu.get(window.start_s // args.window, {})
        print(
            f"{window.start_s:>6} {window.threads:>8} {n:>8} {n / args.window:>7.1f} "
            f"{percentile(window.elapsed, 50):>6.0f} {percentile(window.elapsed, 95):>6.0f} "
            f"{window.errors:>5}"
            + "".join(f" {usage.get(name, float('nan')):>12.0f}%" for name in services)
        )


if __name__ == "__main__":
    main()
