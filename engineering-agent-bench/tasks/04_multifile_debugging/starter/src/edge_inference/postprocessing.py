"""Detection overlap filtering."""

from __future__ import annotations

from typing import TypedDict


class Detection(TypedDict):
    box: tuple[float, float, float, float]
    score: float
    class_id: int


def _iou(a: tuple[float, float, float, float], b: tuple[float, float, float, float]) -> float:
    x1, y1 = max(a[0], b[0]), max(a[1], b[1])
    x2, y2 = min(a[2], b[2]), min(a[3], b[3])
    intersection = max(0.0, x2 - x1) * max(0.0, y2 - y1)
    area_a = max(0.0, a[2] - a[0]) * max(0.0, a[3] - a[1])
    area_b = max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])
    union = area_a + area_b - intersection
    return intersection / union if union > 0 else 0.0


def nms(detections: list[Detection], iou_threshold: float) -> list[Detection]:
    """Return score-ordered detections after non-maximum suppression."""
    if not 0 <= iou_threshold <= 1:
        raise ValueError("IoU threshold must be between zero and one")
    kept: list[Detection] = []
    for candidate in sorted(detections, key=lambda item: item["score"], reverse=True):
        if all(_iou(candidate["box"], prior["box"]) <= iou_threshold for prior in kept):
            kept.append(candidate)
    return kept
