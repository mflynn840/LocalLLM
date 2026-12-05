from __future__ import annotations

import unittest

from edge_inference.backends.onnx import normalize as onnx_normalize
from edge_inference.backends.pytorch import normalize as pytorch_normalize
from edge_inference.geometry import restore_box
from edge_inference.metrics import aggregate_accuracy
from edge_inference.postprocessing import nms
from edge_inference.preprocessing import letterbox
from edge_inference.tracking import Tracker
from edge_inference.utils.config import merge_config
from edge_inference.utils.timing import measure
from edge_inference.data.video_loader import FrameHistory


class PublicRegressionTests(unittest.TestCase):
    def test_rectangular_letterbox_centers_padding_in_each_dimension(self) -> None:
        transform = letterbox(640, 480, 800, 600)
        self.assertEqual((transform.pad_left, transform.pad_top), (0, 0))
        wide = letterbox(1600, 900, 640, 640)
        self.assertEqual(wide.pad_top, 140)

    def test_restore_box_clips_x_to_width_and_y_to_height(self) -> None:
        transform = letterbox(1200, 600, 640, 640)
        restored = restore_box((0, transform.pad_top, 640, transform.pad_top + 320), transform)
        self.assertAlmostEqual(restored[2], 1200)
        self.assertAlmostEqual(restored[3], 600)

    def test_backends_use_identical_rgb_normalization(self) -> None:
        image = [[[0, 127, 255]]]
        self.assertEqual(pytorch_normalize(image), onnx_normalize(image))

    def test_overlapping_different_classes_are_both_retained(self) -> None:
        detections = [
            {"box": (0, 0, 10, 10), "score": 0.9, "class_id": 1},
            {"box": (0, 0, 10, 10), "score": 0.8, "class_id": 2},
        ]
        self.assertEqual(len(nms(detections, 0.5)), 2)

    def test_tracker_retains_ids_during_configured_short_occlusion(self) -> None:
        tracker = Tracker(max_age=2)
        detection = {"box": (0, 0, 10, 10), "score": 0.9, "class_id": 1}
        first = tracker.update([detection])[0]["track_id"]
        tracker.update([])
        tracker.update([])
        second = tracker.update([detection])[0]["track_id"]
        self.assertEqual(first, second)

    def test_measurement_waits_for_asynchronous_work(self) -> None:
        events: list[str] = []
        value, _ = measure(lambda: events.append("operation"), lambda: events.append("sync"))
        self.assertIsNone(value)
        self.assertEqual(events, ["sync", "operation", "sync"])

    def test_metric_is_independent_of_batch_partition(self) -> None:
        self.assertAlmostEqual(aggregate_accuracy([{"correct": 1, "total": 1}, {"correct": 0, "total": 9}]), 0.1)
        self.assertAlmostEqual(aggregate_accuracy([{"correct": 1, "total": 10}]), 0.1)

    def test_cli_values_override_file_and_default_values(self) -> None:
        result = merge_config({"threshold": 0.2}, {"threshold": 0.4}, {"threshold": 0.8})
        self.assertEqual(result["threshold"], 0.8)

    def test_video_frame_history_is_bounded(self) -> None:
        frames = FrameHistory[int](max_frames=3)
        for frame in range(10):
            frames.append(frame)
        self.assertEqual(len(frames), 3)
        self.assertEqual(frames.frames, [7, 8, 9])


if __name__ == "__main__":
    unittest.main()
