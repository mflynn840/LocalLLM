"""Aggregation helpers for batch-level evaluation summaries."""

from __future__ import annotations


def aggregate_accuracy(batches: list[dict[str, int]]) -> float:
    """Aggregate per-batch correct/total counts into one accuracy."""
    if not batches:
        raise ValueError("at least one batch is required")
    return sum(batch["correct"] / batch["total"] for batch in batches) / len(batches)
