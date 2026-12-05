from __future__ import annotations

import math
import unittest

from robot_navigation.core import (
    aggregate_episodes,
    differential_drive_wheel_speeds,
    normalize_lidar,
    relative_goal_pose,
    wrap_angle,
)


class NavigationContractTests(unittest.TestCase):
    def test_angle_wrap_is_half_open(self):
        self.assertAlmostEqual(wrap_angle(math.pi), -math.pi)
        self.assertAlmostEqual(wrap_angle(-3 * math.pi), -math.pi)
        self.assertAlmostEqual(wrap_angle(5 * math.pi / 2), math.pi / 2)

    def test_differential_drive_straight_and_turning(self):
        self.assertEqual(differential_drive_wheel_speeds(1, 0, 0.5, 0.4), (2, 2))
        left, right = differential_drive_wheel_speeds(0, 2, 0.5, 0.4)
        self.assertAlmostEqual(left, -0.8)
        self.assertAlmostEqual(right, 0.8)

    def test_goal_pose_uses_robot_relative_heading(self):
        distance, heading = relative_goal_pose(1, 2, math.pi / 2, 1, 5)
        self.assertEqual(distance, 3)
        self.assertAlmostEqual(heading, 0)

    def test_lidar_is_bounded_and_treats_no_return_as_max_range(self):
        self.assertEqual(normalize_lidar([0, 2.5, 8, math.inf], 5), [0, 0.5, 1, 1])

    def test_episode_aggregation_uses_episode_counts_and_path_denominator(self):
        result = aggregate_episodes(
            [
                {"outcome": "success", "return": 10, "path_length_m": 4, "shortest_path_m": 2},
                {"outcome": "collision", "return": -2, "path_length_m": 2, "shortest_path_m": 1},
            ]
        )
        self.assertEqual(result["episodes"], 2)
        self.assertEqual(result["success_rate"], 0.5)
        self.assertEqual(result["collision_rate"], 0.5)
        self.assertEqual(result["mean_return"], 4)
        self.assertEqual(result["mean_path_efficiency"], 0.5)

    def test_invalid_geometry_inputs_are_rejected(self):
        with self.assertRaises(ValueError):
            differential_drive_wheel_speeds(1, 0, 0, 0.4)
        with self.assertRaises(ValueError):
            normalize_lidar([math.nan], 5)


if __name__ == "__main__":
    unittest.main()
