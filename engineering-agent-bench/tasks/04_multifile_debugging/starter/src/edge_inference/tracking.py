"""Greedy IoU tracker used by the deterministic pipeline fixture."""

from __future__ import annotations

from .postprocessing import Detection, _iou


class Tracker:
    def __init__(self, max_age: int = 2, match_iou: float = 0.1):
        if max_age < 0 or not 0 <= match_iou <= 1:
            raise ValueError("invalid tracker limits")
        self.max_age = max_age
        self.match_iou = match_iou
        self._next_id = 1
        self._tracks: dict[int, dict[str, object]] = {}

    def update(self, detections: list[Detection]) -> list[dict[str, object]]:
        unmatched = set(self._tracks)
        output: list[dict[str, object]] = []
        for detection in detections:
            best_id = None
            best_iou = self.match_iou
            for track_id in unmatched:
                prior = self._tracks[track_id]
                if prior["class_id"] != detection["class_id"]:
                    continue
                overlap = _iou(detection["box"], prior["box"])  # type: ignore[arg-type]
                if overlap > best_iou:
                    best_id, best_iou = track_id, overlap
            if best_id is None:
                best_id = self._next_id
                self._next_id += 1
            else:
                unmatched.remove(best_id)
            self._tracks[best_id] = {
                "box": detection["box"],
                "class_id": detection["class_id"],
                "age": 0,
            }
            output.append({"track_id": best_id, **detection})
        for track_id in unmatched:
            track = self._tracks[track_id]
            age = int(track["age"]) + 1
            track["age"] = age
            if age >= self.max_age:
                del self._tracks[track_id]
        return output
