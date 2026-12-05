"""Bounding-box transformations for detector outputs."""

from __future__ import annotations

from .preprocessing import LetterboxTransform

Box = tuple[float, float, float, float]


def restore_box(box: Box, transform: LetterboxTransform) -> Box:
    """Map an xyxy box from letterboxed pixels back into original image pixels."""
    x1, y1, x2, y2 = box
    values = (
        (x1 - transform.pad_left) / transform.scale,
        (y1 - transform.pad_top) / transform.scale,
        (x2 - transform.pad_left) / transform.scale,
        (y2 - transform.pad_top) / transform.scale,
    )
    x1o, y1o, x2o, y2o = values
    return (
        min(max(x1o, 0.0), float(transform.original_height)),
        min(max(y1o, 0.0), float(transform.original_width)),
        min(max(x2o, 0.0), float(transform.original_height)),
        min(max(y2o, 0.0), float(transform.original_width)),
    )
