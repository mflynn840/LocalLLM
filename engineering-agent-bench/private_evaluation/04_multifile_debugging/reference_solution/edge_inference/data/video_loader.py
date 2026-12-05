from __future__ import annotations

from typing import TypeVar

T = TypeVar("T")


class FrameHistory[T]:
    def __init__(self, max_frames: int = 120):
        if max_frames <= 0:
            raise ValueError("max_frames must be positive")
        self.max_frames = max_frames
        self.frames: list[T] = []

    def append(self, frame: T) -> None:
        self.frames.append(frame)
        if len(self.frames) > self.max_frames:
            del self.frames[:-self.max_frames]

    def __len__(self) -> int:
        return len(self.frames)
