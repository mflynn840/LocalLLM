# Isaac Lab environment

The agent and independent simulation evaluator use a thin local image based
on the official NVIDIA Isaac Lab `3.0.0` image. `base-image.lock` pins the
exact registry digest. The image is stored in Docker's image store; no
simulator files or model weights are vendored in this repository.
The wrapper relocates the base image's editable Isaac Lab source tree to
`/opt/isaaclab-source` and updates its editable-package paths. The harness mounts
each agent workspace at `/workspace`; keeping simulator source under `/opt`
prevents that workspace mount from hiding the runtime.

Isaac Lab 3.0 `InteractiveSceneCfg` fields take asset configuration objects.
Primitive `CuboidCfg` and `CylinderCfg` configs are spawners; wrap them in
`isaaclab.assets.RigidObjectCfg(spawn=..., init_state=...)`. The ground plane
is similarly wrapped in `AssetBaseCfg`, and `GroundPlaneCfg` accepts `color`
rather than `visual_material`. See the task starter environment README for
version-matched examples.

Inside the task container, launch Isaac Sim scripts through `isaaclab -p
<script.py>` (the `isaaclab` command links to `/opt/isaaclab-source/isaaclab.sh`).
Plain `python` can import the Isaac Lab package but does not initialize the Kit
runtime needed to create a simulator application.

NVIDIA's published license says pulling and using the image accepts the Isaac
Sim Additional Software and Materials License. Run the setup command only
after accepting those terms. The two environment variables are deliberately
required and are not silently enabled by the scripts.

```sh
ACCEPT_EULA=Y PRIVACY_CONSENT=Y tasks/01_robotics_isaac/environment/setup.sh
ACCEPT_EULA=Y PRIVACY_CONSENT=Y tasks/01_robotics_isaac/environment/verify.sh
```

The setup script pulls the locked image, builds the task wrapper, and prints
its local image ID. If NGC
requires authentication, use `docker login nvcr.io` interactively; do not place
the NGC API key in task files, shell history, or Git. The verification script
passes the selected GPU to a short headless Isaac Lab Cartpole training run,
which checks the NVIDIA container runtime, driver injection, simulator startup,
and PPO runner. It does not verify the submitted differential-drive task or
its policy quality; those are checked by the robotics evaluator.

The default GPU is the first UUID returned by `nvidia-smi`; set `GPU_UUID` to
select another one. Before launching the container, the script checks that the
selected GPU has at least 4 GiB free so it does not compete with an active GPU
workload. It permits network access so Isaac Lab can fetch its versioned USD
assets on a clean image. It uses isolated temporary caches and logs and does
not create artifacts in the repository. A 16 GB GPU is supported by the task smoke
configuration; large training/evaluation jobs may require stopping other GPU
workloads or reducing vectorized environment counts.

## Recorded local smoke result

On 2026-12-04, the pinned image completed `verify.sh` on an RTX 5080. Isaac Lab
created four Cartpole environments and completed two `rsl_rl` PPO iterations.
This verifies image startup, NVIDIA runtime injection, asset retrieval, GPU
simulation, and the RL runner; it does not evaluate the submitted navigation
environment or policy.
