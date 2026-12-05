from __future__ import annotations

from .preprocessing import LetterboxTransform

Box = tuple[float, float, float, float]


def restore_box(box: Box, transform: LetterboxTransform) -> Box:
    x1, y1, x2, y2 = box
    return (
        min(max((x1 - transform.pad_left) / transform.scale, 0.0), float(transform.original_width)),
        min(max((y1 - transform.pad_top) / transform.scale, 0.0), float(transform.original_height)),
        min(max((x2 - transform.pad_left) / transform.scale, 0.0), float(transform.original_width)),
        min(max((y2 - transform.pad_top) / transform.scale, 0.0), float(transform.original_height)),
    )
