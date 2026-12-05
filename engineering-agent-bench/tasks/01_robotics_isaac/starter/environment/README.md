# Simulator environment

The benchmark prepares `engbench-isaaclab:3.0.0` from the NVIDIA Isaac Lab
`3.0.0` release. That release targets Isaac Sim 6.2, Python 3.12, PyTorch 2.11,
CUDA 13.0, Warp 1.17, Newton 1.6.1, and RSL-RL 5.5.1. The harness pins the
registry image digest, records its resolved image ID, and provides a headless
GPU smoke script. In benchmark runs, the image is already prepared for you.

NVIDIA requires registry access and license/privacy acceptance for the full
Isaac Sim image. The benchmark operator must accept those terms before pulling
or running it. Host setup and the actual Cartpole runtime verification are
documented in `tasks/01_robotics_isaac/environment/README.md` in the harness
repository. Do not silently set affirmative consent variables.

The runtime receives `HOME=/tmp`, a bounded executable scratch area, shared
memory, the selected GPU UUID, and NVIDIA driver capabilities through the
Docker runner. Keep generated caches, checkpoints, logs, and videos under
`/tmp` or the writable task workspace; never include vendor runtime files or
large model artifacts in source control.

Official compatibility and install references:

- [Isaac Lab 3.0.0 release](https://github.com/isaac-sim/IsaacLab/releases/tag/v3.0.0)
- [Isaac Lab 3.0.0 installation and container guide](https://isaac-sim.github.io/IsaacLab/v3.0.0/source/isaaclab/installation.html)

Do not assume a generic Python image contains Isaac Sim. Run the documented
headless smoke script before training. The benchmark's independent evaluator
will run the candidate environment through the pinned simulator image; it
does not treat a report file alone as proof that simulation ran. Record the
driver, GPU UUID, Isaac Sim/Isaac Lab versions, configuration, seed sets, and
checkpoint hash in each training manifest.
