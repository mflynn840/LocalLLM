"""Small baseband helpers. Repair the deliberately incorrect math."""
from __future__ import annotations

import cmath
import math


def cola_normalization(window: list[float], hop: int) -> list[float]:
    if not window or hop <= 0 or len(window) % hop:
        raise ValueError("window length must be a positive multiple of hop")
    gain = [0.0] * hop
    for index, value in enumerate(window):
        gain[index % hop] += value
    return gain


def correct_phase(samples: list[complex], phase: float) -> list[complex]:
    return [sample * cmath.exp(1j * phase) for sample in samples]


def evm_rms(received: list[complex], reference: list[complex]) -> float:
    if len(received) != len(reference) or not reference:
        raise ValueError("vectors must be nonempty and equal length")
    error = sum(abs(value - target) for value, target in zip(received, reference))
    energy = sum(abs(target) for target in reference)
    return error / energy if energy else math.inf
