"""Descriptive statistics without claims of significance for small samples."""

from __future__ import annotations

import math
from statistics import mean, median, quantiles, stdev
from typing import Any

from .core import is_quality_observation


def describe(values: list[float]) -> dict[str, Any]:
    count = len(values)
    result: dict[str, Any] = {
        "n": count,
        "mean": None,
        "median": None,
        "stdev": None,
        "min": None,
        "max": None,
        "iqr": None,
        "ci95": None,
    }
    if not values:
        return result
    result.update(mean=mean(values), median=median(values), min=min(values), max=max(values))
    if count >= 2:
        result["stdev"] = stdev(values)
    if count >= 4:
        quartiles = quantiles(values, n=4, method="inclusive")
        result["iqr"] = quartiles[2] - quartiles[0]
    if count >= 30:
        radius = 1.96 * result["stdev"] / math.sqrt(count)
        result["ci95"] = [result["mean"] - radius, result["mean"] + radius]
    return result


def matched_differences(rows: list[dict[str, Any]], model_a: str, model_b: str) -> dict[str, Any]:
    def matched(model: str) -> dict[tuple[Any, ...], float]:
        result = {}
        for row in rows:
            if row.get("model") != model or not is_quality_observation(row):
                continue
            key = (row["task"], row.get("seed"), row.get("context_length"), row["repetition"])
            if key in result:
                raise ValueError(f"duplicate matched observation: {key}")
            result[key] = float(row["score"])
        return result

    a, b = matched(model_a), matched(model_b)
    keys = a.keys() & b.keys()
    return {
        "model_a": model_a,
        "model_b": model_b,
        "difference": "a minus b",
        **describe([a[key] - b[key] for key in keys]),
    }
