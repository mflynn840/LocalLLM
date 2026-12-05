"""Wall-clock timing helper for synchronous and asynchronous inference."""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def measure(
    operation: Callable[[], T], synchronize: Callable[[], None] | None = None
) -> tuple[T, float]:
    """Measure completed work, synchronizing an asynchronous device when requested."""
    start = time.perf_counter()
    result = operation()
    elapsed = time.perf_counter() - start
    return result, elapsed
