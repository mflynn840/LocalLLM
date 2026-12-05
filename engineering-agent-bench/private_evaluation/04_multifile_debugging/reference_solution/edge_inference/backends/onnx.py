from __future__ import annotations


def normalize(image: list[list[list[int]]]) -> list[list[list[float]]]:
    return [[[channel / 255.0 for channel in pixel] for pixel in row] for row in image]
