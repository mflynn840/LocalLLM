"""Pure functions used by tests and reporting without importing Isaac Sim."""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any


def _finite(name: str, value: float) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError(f"{name} must be finite")
    return result


def wrap_angle(angle_rad: float) -> float:
    angle = _finite("angle_rad", angle_rad)
    wrapped = (angle + math.pi) % (2.0 * math.pi) - math.pi
    return 0.0 if wrapped == 0.0 else wrapped


def differential_drive_wheel_speeds(
    linear_mps: float,
    angular_rps: float,
    wheel_radius_m: float,
    track_width_m: float,
) -> tuple[float, float]:
    linear = _finite("linear_mps", linear_mps)
    angular = _finite("angular_rps", angular_rps)
    radius = _finite("wheel_radius_m", wheel_radius_m)
    track = _finite("track_width_m", track_width_m)
    if radius <= 0.0 or track <= 0.0:
        raise ValueError("wheel radius and track width must be positive")
    half_turn_speed = angular * track / 2.0
    return (linear - half_turn_speed) / radius, (linear + half_turn_speed) / radius


def relative_goal_pose(
    robot_x: float,
    robot_y: float,
    robot_yaw_rad: float,
    goal_x: float,
    goal_y: float,
) -> tuple[float, float]:
    x = _finite("robot_x", robot_x)
    y = _finite("robot_y", robot_y)
    yaw = _finite("robot_yaw_rad", robot_yaw_rad)
    gx = _finite("goal_x", goal_x)
    gy = _finite("goal_y", goal_y)
    dx, dy = gx - x, gy - y
    return math.hypot(dx, dy), wrap_angle(math.atan2(dy, dx) - yaw)


def normalize_lidar(ranges_m: Iterable[float], max_range_m: float) -> list[float]:
    maximum = _finite("max_range_m", max_range_m)
    if maximum <= 0.0:
        raise ValueError("max_range_m must be positive")
    result = []
    for value in ranges_m:
        distance = float(value)
        if math.isinf(distance) and distance > 0:
            result.append(1.0)
        elif not math.isfinite(distance) or distance < 0.0:
            raise ValueError("LiDAR ranges must be finite and non-negative or positive infinity")
        else:
            result.append(min(distance / maximum, 1.0))
    return result


def aggregate_episodes(episodes: Iterable[Mapping[str, Any]]) -> dict[str, float | int]:
    rows = list(episodes)
    if not rows:
        raise ValueError("at least one episode is required")
    outcomes = [str(row["outcome"]) for row in rows]
    if any(value not in {"success", "collision", "timeout"} for value in outcomes):
        raise ValueError("episode outcome must be success, collision, or timeout")
    returns = [_finite("return", row["return"]) for row in rows]
    lengths = [_finite("path_length_m", row["path_length_m"]) for row in rows]
    if any(length < 0 for length in lengths):
        raise ValueError("path length cannot be negative")
    efficiency_values = []
    for row, length in zip(rows, lengths, strict=True):
        shortest = _finite("shortest_path_m", row["shortest_path_m"])
        if shortest < 0:
            raise ValueError("shortest path cannot be negative")
        efficiency_values.append(1.0 if length == 0.0 and shortest == 0.0 else shortest / length if length > 0 else 0.0)
    total = len(rows)
    return {
        "episodes": total,
        "successes": outcomes.count("success"),
        "collisions": outcomes.count("collision"),
        "timeouts": outcomes.count("timeout"),
        "success_rate": outcomes.count("success") / total,
        "collision_rate": outcomes.count("collision") / total,
        "timeout_rate": outcomes.count("timeout") / total,
        "mean_return": sum(returns) / total,
        "mean_path_length_m": sum(lengths) / total,
        "mean_path_efficiency": sum(efficiency_values) / total,
    }
