from __future__ import annotations

import unittest

from detection.contracts import summarize_latency, validate_coco_summary, validate_split_manifests


def record(image_id: int, byte: str) -> dict[str, object]:
    return {"image_id": image_id, "sha256": byte * 64}


class DataAndMeasurementContractTests(unittest.TestCase):
    def test_disjoint_manifests_are_valid(self):
        splits = {
            "train": [record(1, "a")],
            "model_selection": [record(2, "b")],
            "calibration": [record(3, "c")],
            "final_validation": [record(4, "d")],
        }
        self.assertTrue(validate_split_manifests(splits)["valid"])

    def test_id_or_content_leakage_is_reported(self):
        splits = {
            "train": [record(1, "a")],
            "model_selection": [record(2, "b")],
            "calibration": [record(3, "c")],
            "final_validation": [record(1, "a")],
        }
        result = validate_split_manifests(splits)
        self.assertFalse(result["valid"])
        self.assertEqual(result["overlaps"]["1"], ["final_validation", "train"])
        self.assertIn("a" * 64, result["duplicate_hashes"])

    def test_latency_summary_uses_nearest_rank_tails(self):
        result = summarize_latency([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 2, 20)
        self.assertEqual(result["median_ms"], 5.5)
        self.assertEqual(result["p95_ms"], 10)
        self.assertEqual(result["p99_ms"], 10)
        self.assertEqual(result["throughput_fps"], 10)

    def test_coco_report_requires_every_class_and_bounded_metrics(self):
        report = {
            "map50": 0.5,
            "map75": 0.4,
            "map50_95": 0.3,
            "ap_small": 0.2,
            "ap_medium": 0.4,
            "ap_large": 0.5,
            "precision": 0.7,
            "recall": 0.6,
            "per_class_ap": [{"class_id": class_id, "ap": 0.5} for class_id in range(80)],
        }
        self.assertTrue(validate_coco_summary(report)["valid"])
        report["per_class_ap"] = report["per_class_ap"][:-1]
        self.assertFalse(validate_coco_summary(report)["valid"])

    def test_invalid_latency_is_rejected(self):
        with self.assertRaises(ValueError):
            summarize_latency([], 1, 1)


if __name__ == "__main__":
    unittest.main()
