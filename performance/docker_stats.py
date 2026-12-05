"""Sample container CPU and memory with `docker stats` while a JMeter run is going.

Used by `run_jmeter.py --stats`; the samples go to docker_stats.csv next to results.jtl, so
timeline.py can line CPU up with latency per window. CPU is docker's figure: 100% is one
fully busy core, so a single-threaded process cannot go much above 100%.
"""

import csv
import json
import subprocess
import threading
import time
from collections import defaultdict
from pathlib import Path

PROJECT = "triptest"
SERVICES = ("booking-service", "supplier-service", "wallet-service", "mysql")
FIELDS = ("epoch_ms", "service", "cpu_pct", "mem_mib")


def service_name(container: str) -> str:
    """triptest-booking-service-1 -> booking-service"""
    return container.removeprefix(f"{PROJECT}-").rsplit("-", 1)[0]


def mebibytes(usage: str) -> float:
    """'59.12MiB / 7.429GiB' -> 59.12"""
    value = usage.split("/")[0].strip()
    for unit, factor in (("GiB", 1024), ("MiB", 1), ("KiB", 1 / 1024), ("B", 1 / 1024**2)):
        if value.endswith(unit):
            return round(float(value[: -len(unit)]) * factor, 1)
    return float("nan")


def sample_once() -> list[dict[str, str | float]]:
    output = subprocess.run(
        ["docker", "stats", "--no-stream", "--format", "{{json .}}"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    now = int(time.time() * 1000)
    rows = []
    for line in output.splitlines():
        stat = json.loads(line)
        service = service_name(stat["Name"])
        if service in SERVICES:
            rows.append(
                {
                    "epoch_ms": now,
                    "service": service,
                    "cpu_pct": float(stat["CPUPerc"].rstrip("%")),
                    "mem_mib": mebibytes(stat["MemUsage"]),
                }
            )
    return rows


class StatsSampler:
    """Background thread that appends a docker stats sample to a CSV until stopped.
    One `docker stats --no-stream` call takes about 2 s, which sets the sampling interval."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, daemon=True)

    def __enter__(self) -> "StatsSampler":
        self._thread.start()
        return self

    def __exit__(self, *exc: object) -> None:
        self._stop.set()
        self._thread.join(timeout=10)

    def _loop(self) -> None:
        with self.path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=FIELDS)
            writer.writeheader()
            while not self._stop.is_set():
                try:
                    writer.writerows(sample_once())
                    handle.flush()
                except (subprocess.CalledProcessError, ValueError, KeyError):
                    self._stop.wait(1)


def load(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def summarise(path: Path) -> dict[str, dict[str, float]]:
    """Per service over the whole run: mean and max CPU %, max memory."""
    cpu: dict[str, list[float]] = defaultdict(list)
    mem: dict[str, list[float]] = defaultdict(list)
    for row in load(path):
        cpu[row["service"]].append(float(row["cpu_pct"]))
        mem[row["service"]].append(float(row["mem_mib"]))
    return {
        service: {
            "cpu_mean_pct": round(sum(values) / len(values), 1),
            "cpu_max_pct": round(max(values), 1),
            "mem_max_mib": round(max(mem[service]), 1),
            "samples": len(values),
        }
        for service, values in sorted(cpu.items())
    }


def worker_counts() -> dict[str, int]:
    """uvicorn --workers of each running service, read from the container's command."""
    counts = {}
    for service in SERVICES[:3]:
        result = subprocess.run(
            ["docker", "inspect", "--format", "{{json .Config.Cmd}}", f"{PROJECT}-{service}-1"],
            capture_output=True,
            text=True,
        )
        if result.returncode != 0:
            continue
        command = json.loads(result.stdout)
        has_flag = "--workers" in command
        counts[service] = int(command[command.index("--workers") + 1]) if has_flag else 1
    return counts
