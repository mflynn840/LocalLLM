"""System-wide resource sampling; values are not attributed to the model."""

from __future__ import annotations

import csv
import json
import threading
import time
from importlib.metadata import entry_points
from pathlib import Path

import psutil

from .gpu import NvidiaSmiStream
from .gpu import amd as amd_sample


class ResourceSampler:
    def __init__(self, path: Path, interval: float = 0.5, server_pid: int | None = None):
        self.path = path
        self.server_pid = server_pid
        self.interval = interval
        self.providers = []
        self.errors: list[str] = []
        for entry in entry_points(group="engineering_bench.monitors"):
            try:
                self.providers.append((entry.name, entry.load()))
            except Exception as exc:  # noqa: BLE001 - record unavailable optional providers
                self.errors.append(f"{entry.name}: {type(exc).__name__}: {exc}")
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join()

    def _run(self) -> None:
        try:
            self._sample_loop()
        except Exception as exc:  # noqa: BLE001 - report monitor failure without hiding it
            self.errors.append(f"sampler: {type(exc).__name__}: {exc}")

    def _sample_loop(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        nvidia_stream = NvidiaSmiStream(self.interval)
        try:
            nvidia_stream.start()
            process = psutil.Process()
            server = None
            if self.server_pid is not None:
                try:
                    server = psutil.Process(self.server_pid)
                except psutil.Error as exc:
                    self.errors.append(f"server process unavailable: {type(exc).__name__}")
            with self.path.open("w", newline="") as f:
                writer = csv.DictWriter(
                    f,
                    fieldnames=[
                        "timestamp",
                        "cpu_percent",
                        "ram_used_bytes",
                        "ram_total_bytes",
                        "disk_read_bytes",
                        "disk_write_bytes",
                        "agent_cpu_percent",
                        "agent_rss_bytes",
                        "server_cpu_percent",
                        "server_rss_bytes",
                    ],
                )
                writer.writeheader()
                while True:
                    mem = psutil.virtual_memory()
                    io = psutil.disk_io_counters()
                    server_cpu = server_rss = None
                    if server is not None:
                        try:
                            server_cpu, server_rss = server.cpu_percent(), server.memory_info().rss
                        except psutil.Error as exc:
                            self.errors.append(f"server process unavailable: {type(exc).__name__}")
                            server = None
                    writer.writerow(
                        {
                            "timestamp": time.time(),
                            "cpu_percent": psutil.cpu_percent(),
                            "ram_used_bytes": mem.used,
                            "ram_total_bytes": mem.total,
                            "disk_read_bytes": io.read_bytes if io else None,
                            "disk_write_bytes": io.write_bytes if io else None,
                            "agent_cpu_percent": process.cpu_percent(),
                            "agent_rss_bytes": process.memory_info().rss,
                            "server_cpu_percent": server_cpu,
                            "server_rss_bytes": server_rss,
                        }
                    )
                    f.flush()
                    with self.path.with_name("gpu_resources.jsonl").open("a") as gpu_log:
                        readings = nvidia_stream.drain()
                        readings.extend(
                            {"timestamp": time.time(), **reading} for reading in amd_sample()
                        )
                        for reading in readings:
                            gpu_log.write(json.dumps(reading) + "\n")
                        for name, provider in self.providers:
                            try:
                                for reading in provider():
                                    gpu_log.write(
                                        json.dumps(
                                            {"timestamp": time.time(), "provider": name, **reading}
                                        )
                                        + "\n"
                                    )
                            except Exception as exc:  # noqa: BLE001 - provider errors must not kill the sampler
                                gpu_log.write(
                                    json.dumps(
                                        {
                                            "timestamp": time.time(),
                                            "provider": name,
                                            "available": False,
                                            "reason": type(exc).__name__,
                                        }
                                    )
                                    + "\n"
                                )
                    if self._stop.wait(self.interval):
                        break
        finally:
            nvidia_stream.stop()
            with self.path.with_name("gpu_resources.jsonl").open("a") as gpu_log:
                for reading in nvidia_stream.drain():
                    gpu_log.write(json.dumps(reading) + "\n")
