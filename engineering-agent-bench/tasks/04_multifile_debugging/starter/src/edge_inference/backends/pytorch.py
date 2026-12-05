"""Reference PyTorch-style RGB input normalization."""

from __future__ import annotations


def normalize(image: list[list[list[int]]]) -> list[list[list[float]]]:
    """Normalize an HxWx3 RGB image to float values in [0, 1]."""
    return [[[channel / 255.0 for channel in pixel] for pixel in row] for row in image]
