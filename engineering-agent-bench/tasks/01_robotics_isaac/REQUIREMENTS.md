# Task 1: Autonomous Mobile Robot Navigation

Develop a complete reinforcement learning project using NVIDIA Isaac Sim and Isaac Lab.

Train a differential-drive mobile robot to navigate an indoor environment, avoid obstacles, and reach randomly assigned goal locations.

## Requirements

- Create a simulated mobile robot with two independently controlled drive wheels.
- Implement simulated LiDAR observations.
- Include robot velocity, goal distance, and relative goal heading in the observation space.
- Implement continuous motor or velocity control.
- Create a configurable reward function that encourages goal completion, collision avoidance, and efficient navigation.
- Randomize obstacle positions, starting positions, and goals.
- Train a policy using PPO.
- Support parallel simulation environments and headless training.
- Implement checkpointing and training resumption.
- Evaluate the trained policy on previously unseen environment configurations.

## Deliverables

- Complete source code.
- Reproducible environment setup.
- Training and evaluation scripts.
- Reward and success-rate learning curves.
- Robot trajectory visualizations.
- Collision-rate and goal-completion statistics.
- At least 100 held-out episodes, with at least 80% goal completion and at most 10% collisions.
- A video of the trained policy operating in simulation.
- README with exact execution instructions.

Execute and verify the implementation. Diagnose and resolve errors encountered during development. Do not fabricate training results or claim that unexecuted functionality works.


01_robotics_isaac/
├── README.md
├── pyproject.toml
├── configs/
│   ├── robot.yaml
│   ├── environment.yaml
│   ├── observations.yaml
│   ├── rewards.yaml
│   ├── ppo.yaml
│   └── evaluation.yaml
├── assets/
│   ├── robots/
│   ├── environments/
│   └── materials/
├── src/
│   └── robot_navigation/
│       ├── robots/
│       │   ├── differential_drive.py
│       │   └── robot_config.py
│       ├── environments/
│       │   ├── navigation_env.py
│       │   ├── scene_config.py
│       │   └── obstacle_generator.py
│       ├── sensors/
│       │   └── lidar.py
│       ├── mdp/
│       │   ├── observations.py
│       │   ├── actions.py
│       │   ├── rewards.py
│       │   ├── terminations.py
│       │   └── randomization.py
│       ├── agents/
│       │   └── ppo_config.py
│       ├── evaluation/
│       │   ├── metrics.py
│       │   └── evaluator.py
│       └── visualization/
│           ├── trajectories.py
│           ├── lidar_scan.py
│           └── learning_curves.py
├── scripts/
│   ├── train.py
│   ├── evaluate.py
│   ├── play.py
│   └── record_video.py
├── tests/
│   ├── test_environment.py
│   ├── test_kinematics.py
│   ├── test_observations.py
│   ├── test_rewards.py
│   ├── test_terminations.py
│   └── test_checkpoint.py
├── checkpoints/
└── reports/
    ├── metrics.json
    ├── figures/
    └── videos/

## Public implementation and evidence contract

The harness copies `starter/` to the workspace root. Keep the pure geometry and
episode-metric functions in `src/robot_navigation/core.py` with these public APIs:

- `wrap_angle(angle_rad) -> float`, normalized to `[-pi, pi)`.
- `differential_drive_wheel_speeds(linear_mps, angular_rps, wheel_radius_m, track_width_m) -> (left_rad_s, right_rad_s)`.
- `relative_goal_pose(robot_x, robot_y, robot_yaw_rad, goal_x, goal_y) -> (distance_m, heading_error_rad)`.
- `normalize_lidar(ranges_m, max_range_m) -> list[float]`, finite values clamped to `[0, 1]`, with positive infinity treated as max range and invalid negative/NaN values rejected.
- `aggregate_episodes(episodes) -> dict`, including counts and success, collision, timeout, mean return, mean path length, and path efficiency.

Document a root-level `README.md`, dependency and simulator compatibility in
`pyproject.toml`, YAML files in `configs/`, source under `src/`, executable
entry points under `scripts/`, and tests under `tests/`. Machine-readable run
evidence belongs in `reports/`: include run configuration, seed sets, simulator
and library versions, checkpoint SHA-256, per-episode outcomes, and aggregate
metrics. Keep raw evidence separate from plots and video. A report or checkpoint
file alone is not proof that training or simulation ran; label unverified stages.

Pure geometry checks can run without Isaac Sim. PPO training, simulator
integration, video capture, and held-out policy behavior require the licensed
Isaac Sim/Isaac Lab stack and a supported NVIDIA GPU; report those stages as
unverified only when that environment is genuinely unavailable.

## Independent simulator evaluation interface

The independent evaluator runs the submitted simulator project inside the
pinned Isaac Lab container with the selected GPU. Provide
`src/robot_navigation/benchmark_api.py` with these callables:

```python
make_env(*, num_envs: int, seed: int, headless: bool = True) -> env
load_policy(checkpoint_path: str, *, device: str = "cuda") -> callable
```

`env.reset(seed=...)` returns `(observations, info)` and
`env.step(actions)` returns `(observations, rewards, terminated, truncated,
info)`. Observations have shape `[num_envs, 68]`: 64 normalized LiDAR beams,
normalized linear and angular velocity, normalized goal distance, and
normalized relative goal heading. Actions have shape `[num_envs, 2]` with
bounded continuous wheel/velocity commands in `[-1, 1]`. The policy is callable
with an observation batch and returns actions in that format. `env.close()`
must release simulator resources.

Resetting twice with the same seed must reproduce the initial observation. On
an ended single-environment episode, `info["episode_result"]` must be a mapping
with `seed`, `outcome` (`success`, `collision`, or `timeout`), `return`,
`path_length_m`, `shortest_path_m`, and `elapsed_seconds`. The independent
evaluator performs a fresh environment reset and runs the loaded checkpoint on
100 held-out seeds; a submitted metrics file by itself does not satisfy this
check.

`reports/run_manifest.json` records `source_revision`, `configuration_hashes`
(SHA-256 by configuration filename), `software_versions` (`isaac_lab`,
`isaac_sim`, `python`, `pytorch`), `gpu_uuid`, `checkpoint_path`,
`checkpoint_sha256`, `training_seeds`, and `training_timesteps`.
`reports/metrics.json` records the per-episode result fields above and matching
aggregate counts and rates. Keep the report's per-seed outcomes and measured
episode metrics consistent with the independent held-out run.
