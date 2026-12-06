"""Best-effort GPU telemetry. Metrics are device-wide, not model attributed."""

from __future__ import annotations

import csv
import io
import itertools
import queue
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any


def _number(value: str) -> float | None:
    try:
        return float(value.strip())
    except ValueError:
        return None


_NVIDIA_FIELDS = "uuid,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,clocks.gr"


def _nvidia_row(row: list[str], timestamp: float | None = None) -> dict[str, Any]:
    if len(row) != 7:
        return {"provider": "nvidia", "available": False, "reason": "malformed output"}
    return {
        "timestamp": time.time() if timestamp is None else timestamp,
        "provider": "nvidia",
        "available": True,
        "device_id": row[0].strip(),
        "gpu_percent": _number(row[1]),
        "vram_used_mib": _number(row[2]),
        "vram_total_mib": _number(row[3]),
        "temperature_c": _number(row[4]),
        "power_w": _number(row[5]),
        "clock_mhz": _number(row[6]),
    }


def nvidia() -> list[dict[str, Any]]:
    if not shutil.which("nvidia-smi"):
        return [{"provider": "nvidia", "available": False, "reason": "nvidia-smi unavailable"}]
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=" + _NVIDIA_FIELDS, "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return [{"provider": "nvidia", "available": False, "reason": type(exc).__name__}]
    output: list[dict[str, Any]] = []
    for row in csv.reader(io.StringIO(result.stdout)):
        output.append(_nvidia_row(row))
    return output or [{"provider": "nvidia", "available": False, "reason": "no devices"}]


class NvidiaSmiStream:
    """Keep one NVML client alive; short-lived WSL GPU-PV NVML clients leak host pool."""

    def __init__(self, interval: float):
        self.interval_ms = max(100, round(interval * 1000))
        self._process: subprocess.Popen[str] | None = None
        self._reader: threading.Thread | None = None
        self._stopping = threading.Event()
        self._readings: queue.Queue[dict[str, Any]] = queue.Queue(maxsize=256)

    def _publish(self, reading: dict[str, Any]) -> None:
        reading.setdefault("timestamp", time.time())
        try:
            self._readings.put_nowait(reading)
        except queue.Full:
            try:
                self._readings.get_nowait()
            except queue.Empty:
                pass
            try:
                self._readings.put_nowait(reading)
            except queue.Full:
                pass

    def start(self) -> None:
        executable = shutil.which("nvidia-smi")
        if not executable:
            self._publish(
                {"provider": "nvidia", "available": False, "reason": "nvidia-smi unavailable"}
            )
            return
        try:
            self._process = subprocess.Popen(
                [
                    executable,
                    "--query-gpu=" + _NVIDIA_FIELDS,
                    "--format=csv,noheader,nounits",
                    "-lms",
                    str(self.interval_ms),
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except OSError as exc:
            self._publish(
                {
                    "provider": "nvidia",
                    "available": False,
                    "reason": type(exc).__name__,
                }
            )
            return
        self._reader = threading.Thread(target=self._read_output, daemon=True)
        self._reader.start()

    def _read_output(self) -> None:
        process = self._process
        if process is None or process.stdout is None:
            return
        try:
            for line in process.stdout:
                if not line.strip():
                    continue
                self._publish(_nvidia_row(next(csv.reader([line])), time.time()))
        except (OSError, ValueError) as exc:
            if not self._stopping.is_set():
                self._publish(
                    {
                        "provider": "nvidia",
                        "available": False,
                        "reason": type(exc).__name__,
                    }
                )
        return_code = process.wait()
        if not self._stopping.is_set():
            self._publish(
                {
                    "provider": "nvidia",
                    "available": False,
                    "reason": f"nvidia-smi stream exited ({return_code})",
                }
            )

    def drain(self) -> list[dict[str, Any]]:
        readings = []
        while True:
            try:
                readings.append(self._readings.get_nowait())
            except queue.Empty:
                return readings

    def stop(self) -> None:
        self._stopping.set()
        process = self._process
        if process is not None and process.poll() is None:
            try:
                process.terminate()
                process.wait(timeout=2)
            except (OSError, subprocess.TimeoutExpired):
                try:
                    process.kill()
                    process.wait()
                except OSError:
                    pass
        if process is not None and process.stdout is not None:
            try:
                process.stdout.close()
            except OSError:
                pass
        if self._reader is not None:
            self._reader.join(timeout=2)


def amd(sysfs: Path = Path("/sys/class/drm")) -> list[dict[str, Any]]:
    def read(path: Path) -> str | None:
        try:
            return path.read_text().strip()
        except OSError:
            return None

    def number(path: Path, scale: float = 1) -> float | None:
        value = read(path)
        parsed = _number(value) if value is not None else None
        return parsed / scale if parsed is not None else None

    output: list[dict[str, Any]] = []
    for card in sorted(sysfs.glob("card[0-9]*")):
        if not card.name[4:].isdigit():
            continue
        device = card / "device"
        if read(device / "vendor") != "0x1002":
            continue
        hwmons = list((device / "hwmon").glob("hwmon*"))
        hw = hwmons[0] if hwmons else None
        output.append(
            {
                "provider": "amd",
                "available": True,
                "device_id": read(device / "unique_id") or device.resolve().name,
                "gpu_percent": number(device / "gpu_busy_percent"),
                "vram_used_mib": number(device / "mem_info_vram_used", 1048576),
                "vram_total_mib": number(device / "mem_info_vram_total", 1048576),
                "temperature_c": number(hw / "temp1_input", 1000) if hw else None,
                "power_w": number(hw / "power1_average", 1000000) if hw else None,
                "clock_mhz": None,
            }
        )
    return output or [{"provider": "amd", "available": False, "reason": "no AMD sysfs devices"}]


def sample() -> list[dict[str, Any]]:
    timestamp = time.time()
    return [{"timestamp": timestamp, **entry} for entry in nvidia() + amd()]


def energy_joules(samples: list[tuple[float, float]]) -> float | None:
    """Integrate device-wide power; requires at least two ordered readings."""
    ordered = sorted(samples)
    if len(ordered) < 2:
        return None
    return sum((t2 - t1) * (p1 + p2) / 2 for (t1, p1), (t2, p2) in itertools.pairwise(ordered))
