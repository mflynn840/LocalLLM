from __future__ import annotations


def aggregate_accuracy(batches: list[dict[str, int]]) -> float:
    if not batches:
        raise ValueError("at least one batch is required")
    correct = 0
    total = 0
    for batch in batches:
        batch_correct, batch_total = batch["correct"], batch["total"]
        if batch_total <= 0 or not 0 <= batch_correct <= batch_total:
            raise ValueError("batch counts are invalid")
        correct += batch_correct
        total += batch_total
    return correct / total
