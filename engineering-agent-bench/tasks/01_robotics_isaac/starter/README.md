## Required environment bootstrap

Read `environment/README.md` first. Before task implementation, run:

```sh
./environment/setup.sh
./environment/verify.sh
```

These commands prepare the run-specific workspace and record actual versions;
update the Dockerfile and dependency locks when you add tools. The benchmark
provides its workbench image, while the Dockerfile and scripts are deliverables
for reproducing the project environment on a clean machine.

# Autonomous mobile robot navigation

This starter is copied to the task workspace root. Implement the full Isaac
Lab project described in `PROMPT.md` and `REQUIREMENTS.md`. The dependency-light
geometry and reporting contracts live in `src/robot_navigation/core.py`; the
independent simulator adapter contract is documented in `REQUIREMENTS.md` as
`src/robot_navigation/benchmark_api.py`.

## Local contract checks

```sh
PYTHONPATH=src python -m unittest discover -s public_tests -v
```

These tests do not initialize Isaac Sim, train a policy, or prove simulator
integration. For the simulation runtime, use a clean Python 3.12 environment
with the official Isaac Lab `v3.0.0` release and its supported Isaac Sim 6.2
stack; details and compatibility links are in `environment/README.md`.

The completed project must document the exact environment build, smoke, train,
resume, held-out evaluation, and video commands. The benchmark independently
runs the headless simulator smoke and held-out policy in the pinned Isaac Lab
image with the configured GPU. Store machine-readable run and
episode evidence under `reports/`, plus the SHA-256 of the selected checkpoint.
Do not check generated checkpoints or videos into source control. If licensed
simulator access or a supported GPU is missing, record the stage as blocked.
