from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class LetterboxTransform:
    original_width: int
    original_height: int
    target_width: int
    target_height: int
    scale: float
    resized_width: int
    resized_height: int
    pad_left: int
    pad_top: int


def letterbox(image_width: int, image_height: int, target_width: int, target_height: int) -> LetterboxTransform:
    if min(image_width, image_height, target_width, target_height) <= 0:
        raise ValueError("image and target dimensions must be positive")
    scale = min(target_width / image_width, target_height / image_height)
    resized_width = round(image_width * scale)
    resized_height = round(image_height * scale)
    return LetterboxTransform(
        image_width,
        image_height,
        target_width,
        target_height,
        scale,
        resized_width,
        resized_height,
        (target_width - resized_width) // 2,
        (target_height - resized_height) // 2,
    )
