from __future__ import annotations

import hashlib
import json

from engineering_bench.task_evaluators.robotics import _configurations_valid, _evaluation_artifacts


def test_robotics_configuration_requires_public_eval_targets():
    config = {
        "environment": {"num_envs": 4, "held_out_episodes": 100, "held_out_seed_start": 100000},
        "observations": {"lidar_rays": 64, "lidar_max_range_m": 8},
        "ppo": {"total_timesteps": 1000},
        "evaluation": {
            "episodes": 100,
            "max_steps": 1500,
            "seed_start": 100000,
            "success_threshold": 0.8,
            "max_collision_rate": 0.1,
        },
    }
    assert _configurations_valid(config, [])
    config["evaluation"]["max_collision_rate"] = 0.2
    assert not _configurations_valid(config, [])


def _report_artifacts(root, independent_episodes):
    checkpoint = root / "checkpoints/policy.pt"
    checkpoint.parent.mkdir(parents=True)
    checkpoint.write_bytes(b"deterministic test checkpoint")
    digest = hashlib.sha256(checkpoint.read_bytes()).hexdigest()
    (root / "reports").mkdir()
    episodes = [dict(row) for row in independent_episodes]
    outcomes = [row["outcome"] for row in episodes]
    configs = root / "configs"
    configs.mkdir()
    config_names = (
        "robot.yaml",
        "environment.yaml",
        "observations.yaml",
        "rewards.yaml",
        "ppo.yaml",
        "evaluation.yaml",
    )
    config_hashes = {}
    for name in config_names:
        path = configs / name
        path.write_text("task configuration\n")
        config_hashes[name] = hashlib.sha256(path.read_bytes()).hexdigest()
    successes = outcomes.count("success")
    collisions = outcomes.count("collision")
    timeouts = outcomes.count("timeout")
    (root / "reports/run_manifest.json").write_text(
        json.dumps(
            {
                "source_revision": "git:0123456789abcdef",
                "configuration_hashes": config_hashes,
                "software_versions": {
                    "isaac_lab": "3.0.0",
                    "isaac_sim": "6.2.0",
                    "python": "3.12.14",
                    "pytorch": "2.11.0",
                },
                "gpu_uuid": "GPU-9c620366-a5dd-24c9-bb8a-59b0911d48d2",
                "checkpoint_path": "checkpoints/policy.pt",
                "checkpoint_sha256": digest,
                "training_seeds": [1234],
                "training_timesteps": 1000,
            }
        )
    )
    (root / "reports/metrics.json").write_text(
        json.dumps(
            {
                "episodes": episodes,
                "aggregate": {
                    "episodes": len(episodes),
                    "successes": successes,
                    "collisions": collisions,
                    "timeouts": timeouts,
                    "success_rate": successes / len(episodes),
                    "collision_rate": collisions / len(episodes),
                    "timeout_rate": timeouts / len(episodes),
                },
            }
        )
    )


def test_robotics_report_must_match_independent_episodes(tmp_path):
    rows = [
        {
            "seed": seed,
            "outcome": "success" if seed % 2 == 0 else "timeout",
            "return": 1.0,
            "path_length_m": 2.0,
            "shortest_path_m": 1.5,
            "elapsed_seconds": 3.0,
        }
        for seed in range(100000, 100100)
    ]
    _report_artifacts(tmp_path, rows)
    config = {"ppo": {"total_timesteps": 1000}}
    gpu_uuid = "GPU-9c620366-a5dd-24c9-bb8a-59b0911d48d2"
    valid, details = _evaluation_artifacts(tmp_path, config, rows, gpu_uuid)
    assert valid
    assert details["report_matches_independent_run"]

    changed = [dict(row) for row in rows]
    changed[0]["outcome"] = "collision"
    valid, details = _evaluation_artifacts(tmp_path, config, changed, gpu_uuid)
    assert valid
    assert not details["report_matches_independent_run"]
