"""Best-effort GPU telemetry. Metrics are device-wide, not model attributed."""

from __future__ import annotations

import csv
import io
import itertools
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any


def _number(value: str) -> float | None:
    try:
        return float(value.strip())
    except ValueError:
        return None


def nvidia() -> list[dict[str, Any]]:
    if not shutil.which("nvidia-smi"):
        return [{"provider": "nvidia", "available": False, "reason": "nvidia-smi unavailable"}]
    fields = "uuid,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw,clocks.gr"
    try:
        result = subprocess.run(
            ["nvidia-smi", "--query-gpu=" + fields, "--format=csv,noheader,nounits"],
            capture_output=True,
            text=True,
            timeout=2,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return [{"provider": "nvidia", "available": False, "reason": type(exc).__name__}]
    output: list[dict[str, Any]] = []
    for row in csv.reader(io.StringIO(result.stdout)):
        if len(row) != 7:
            output.append({"provider": "nvidia", "available": False, "reason": "malformed output"})
            continue
        output.append(
            {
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
        )
    return output or [{"provider": "nvidia", "available": False, "reason": "no devices"}]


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
