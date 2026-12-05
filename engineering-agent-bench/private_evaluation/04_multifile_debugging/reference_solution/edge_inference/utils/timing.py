from __future__ import annotations

import time
from collections.abc import Callable
from typing import TypeVar

T = TypeVar("T")


def measure(operation: Callable[[], T], synchronize: Callable[[], None] | None = None) -> tuple[T, float]:
    if synchronize is not None:
        synchronize()
    start = time.perf_counter()
    try:
        result = operation()
    finally:
        if synchronize is not None:
            synchronize()
    return result, time.perf_counter() - start
