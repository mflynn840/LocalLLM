# Robotics navigation delivery checklist

## Environment setup (complete before implementation)

- [ ] Read `environment/README.md` and inspect the base image and dependency locks.
- [ ] Finish the project Dockerfile, setup script, and verification script for the task's actual tools and target architecture.
- [ ] Run `./environment/setup.sh` and `./environment/verify.sh`; retain their measured `reports/environment_setup.json` output.
- [ ] Add ignore rules for generated environments, caches, datasets, checkpoints, model binaries, and other large artifacts.


Check an item only after you have verified it with a command, test, or inspectable artifact. A checked item is a progress aid; the independent evaluator determines the score. Do not invent training or evaluation results. Record any blocked work and the exact reason.

## Reproducible project

- [ ] Keep simulation, robot, sensor, reward, training, evaluation, and visualization code in clearly separated modules.
- [ ] Pin compatible Isaac Sim, Isaac Lab, Python, PyTorch, and RL-library versions.
- [ ] Provide one documented command for a small smoke run and one for the full training run.
- [ ] Record the source revision, configuration, simulator versions, GPU, random seeds, and checkpoint hashes for every run.
- [ ] Explain license, account, GPU, driver, disk, and container prerequisites before installation.
- [ ] Make headless training the reproducible default; document graphical playback separately.
- [ ] Keep generated checkpoints, logs, videos, and reports out of source control.

## Robot and scene

- [ ] Model a differential-drive mobile robot with independently controlled left and right wheels.
- [ ] Define wheel radius, track width, wheel limits, friction, mass, and inertia in configuration.
- [ ] Check that the robot asset loads and that wheel joints respond with the expected sign and units.
- [ ] Build a bounded indoor navigation scene with collision geometry and a documented coordinate frame.
- [ ] Generate obstacles without overlap with the robot, each other, or the goal.
- [ ] Sample reachable start and goal poses with a minimum separation.
- [ ] Reset vectorized environments deterministically when given the same seed.
- [ ] Test scene reset and collision behavior in both one-environment and parallel-environment modes.

## Observation, action, and reward

- [ ] Provide simulated LiDAR with configurable field of view, range, angular resolution, and noise.
- [ ] Transform LiDAR rays and returns consistently between robot and world frames.
- [ ] Include LiDAR, linear and angular velocity, goal distance, and relative goal heading in observations.
- [ ] Normalize observations with documented bounds and handle zero or invalid ranges safely.
- [ ] Use a bounded continuous action space and enforce wheel or velocity limits.
- [ ] Verify differential-drive inverse kinematics against straight, turning, and stationary commands.
- [ ] Configure progress, goal-completion, collision, and time or motion-efficiency reward terms.
- [ ] Bound reward magnitudes and test each reward term independently.
- [ ] Terminate on goal, collision, and time limit with distinct machine-readable reasons.
- [ ] Ensure reset clears episode-local sensor, reward, and termination state.

## PPO training and recovery

- [ ] Use a documented PPO implementation and expose its policy, rollout, optimizer, and schedule settings.
- [ ] Support configurable parallel environments and headless execution.
- [ ] Seed Python, NumPy, PyTorch, the simulator, and each environment where supported.
- [ ] Save checkpoints periodically and retain the best validation checkpoint separately from the latest checkpoint.
- [ ] Resume training from a checkpoint without silently resetting optimizer or environment-step counters.
- [ ] Log episode return, success, collision, timeout, learning rate, throughput, elapsed time, and peak GPU memory.
- [ ] Stop with an actionable error when the simulator, GPU, or required package is unavailable.
- [ ] Do not count a smoke test or pretrained policy as task training.

## Held-out evaluation and evidence

- [ ] Use evaluation seeds disjoint from all training and checkpoint-selection seeds.
- [ ] Run at least 100 held-out episodes and preserve per-episode outcomes.
- [ ] Meet the independent target of at least 80% goal completion and at most 10% collisions.
- [ ] Expose the documented `benchmark_api.py` environment and checkpoint loader contract used by the independent simulator evaluator.
- [ ] Report success, collision, timeout, return, path length, completion time, and path efficiency.
- [ ] Define path efficiency and all denominators, including how incomplete episodes are handled.
- [ ] Produce machine-readable aggregate and per-episode JSON with configuration and checkpoint hashes.
- [ ] Plot reward and success curves with axes, units, and the source run identified.
- [ ] Visualize representative trajectories and a LiDAR scan with scale and coordinate frame.
- [ ] Record a policy demonstration video from the evaluated checkpoint.
- [ ] Verify the checkpoint can be loaded in a fresh evaluation process.
- [ ] Link each reported result to raw logs or an artifact; label unexecuted results as unavailable.

## Tests and final report

- [ ] Add deterministic unit tests for kinematics, observations, reward terms, and terminations.
- [ ] Add simulator integration tests for reset, collision, sensor output, and vectorized stepping.
- [ ] Add checkpoint save, reload, and resumed-step tests.
- [ ] Run the complete supported test suite and retain its output.
- [ ] Document the implementation, exact commands, verified results, failures, and remaining limitations.
- [ ] Re-run the evaluation command from the documented clean setup and confirm the report matches its artifacts.
