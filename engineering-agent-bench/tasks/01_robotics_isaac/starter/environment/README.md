# Project environment setup (required)

Read this guide and finish the environment files before implementing the robot.
The pinned Isaac Lab image is the project image starter. Keep Isaac Sim, Isaac
Lab, CUDA, PyTorch, and `rsl_rl` compatible with one another; do not replace the
simulator stack with a generic Python image. Extend `dependencies.lock` and
add a machine-generated Python lock when you add packages.

The benchmark workbench already runs in the pinned Isaac Lab image and exposes
the selected GPU. Docker is intentionally unavailable inside the agent
container, so `setup.sh` prepares/checks this workspace and `verify.sh` checks
the active runtime and writes the report. The Dockerfile is the clean-machine
image recipe you deliver; do not claim it was built unless an operator builds
it outside the workbench.
The benchmark keeps Isaac Lab source under `/opt/isaaclab-source`, outside the
mounted `/workspace` submission. `setup.sh` and `verify.sh` confirm the
editable Isaac Lab package, simulator installation, `rsl_rl`, and CUDA are
available before implementation.

From the workspace root, run:

```sh
./environment/setup.sh
./environment/verify.sh
PYTHONPATH=src python -m unittest discover -s public_tests -v
```

Use plain `python` for simulator-independent tests. For scripts that create an
Isaac Sim application or environment, run them through the image launcher so
Kit and simulator paths are initialized:

```sh
isaaclab -p scripts/smoke_test.py
```

In this image `isaaclab` points to `/opt/isaaclab-source/isaaclab.sh`. Running
`python scripts/smoke_test.py` directly can import Isaac Lab's Python package
while still failing to locate or start Isaac Sim.

For Isaac Lab 3.0 scene configuration, `InteractiveSceneCfg` fields must be
asset configuration objects. Primitive configs such as `CuboidCfg` and
`CylinderCfg` are spawners: put them in `RigidObjectCfg(spawn=...)` and set
`init_state` on the `RigidObjectCfg`. For example:

```python
from isaaclab.assets import RigidObjectCfg
import isaaclab.sim as sim_utils

wall = RigidObjectCfg(
    prim_path="{ENV_REGEX_NS}/Wall",
    spawn=sim_utils.CuboidCfg(
        size=(2.0, 0.1, 0.5),
        rigid_props=sim_utils.RigidBodyPropertiesCfg(kinematic_enabled=True),
        collision_props=sim_utils.CollisionPropertiesCfg(),
    ),
    init_state=RigidObjectCfg.InitialStateCfg(pos=(0.0, 1.0, 0.25)),
)
```

The ground plane follows the same asset-wrapper pattern with `AssetBaseCfg`;
`GroundPlaneCfg` uses its `color` field (not `visual_material`):

```python
from isaaclab.assets import AssetBaseCfg

ground = AssetBaseCfg(
    prim_path="/World/GroundPlane",
    spawn=sim_utils.GroundPlaneCfg(color=(0.35, 0.35, 0.38)),
)
```

These examples match the installed Isaac Lab 3.0 API. Run the simulator smoke
test after composing the scene so API errors are caught before training.

Before changing the scripts, confirm `python --version`, `isaaclab --help`,
`python -c 'import torch; print(torch.__version__, torch.cuda.is_available())'`,
and the GPU shown by `nvidia-smi`. Setup must fail with an actionable message
if a required tool is missing. Verification writes
`reports/environment_setup.json` with measured versions and the exact locked
base image. Do not write a success report by hand.

Build the completed image on a Docker-enabled host with
`docker build --platform=linux/amd64 -f environment/Dockerfile -t robot-navigation:local .`.
NVIDIA's Isaac Sim license and GPU container runtime are required. Keep
checkpoints, videos, simulator caches, datasets, and credentials outside Git;
the supplied ignore files are the starting point.
