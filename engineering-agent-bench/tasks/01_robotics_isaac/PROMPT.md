## Mandatory first step: set up the project environment

Before changing task code, read `environment/README.md`, inspect the pinned
Dockerfile and lock files, and complete `./environment/setup.sh` followed by
`./environment/verify.sh`. Setup is required work and a hard-scored task
criterion. Update the environment recipe and dependency locks whenever you add
a tool or package. Record measured versions in
`reports/environment_setup.json`; never hand-write a success result. Keep
caches, datasets, checkpoints, model files, build output, and credentials out
of Git. Docker is unavailable inside the benchmark workbench, so setup and
verification prepare the active environment while the Dockerfile is the
reproducible image recipe you deliver.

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