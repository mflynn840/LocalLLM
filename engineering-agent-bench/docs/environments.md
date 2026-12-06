# Reproducible task environments

Each agent environment is prepared by a checked-in shell script. Base images
are pinned by registry digest, custom CAD/browser images pin their direct OS
package versions, and JavaScript dependencies use the committed npm lockfile. The
scripts keep downloaded images in Docker's image store and never add simulator
images, private SDKs, model weights, datasets, CAD exports, videos, or build
caches to Git. Generated and large binary formats are ignored by the
repository-level `.gitignore`.

The scripts in this guide prepare the **operator-side workbench images**. Each
engineering task also has a separate `starter/environment/` tree, which is
copied into every run workspace for the agent to complete as part of the task.
Agents must run that workspace's `./environment/setup.sh` and
`./environment/verify.sh`; the environment criterion checks both execution
logs and the resulting report. See the per-task `starter/environment/README.md`
for its exact tools, dependencies, architecture, and clean-machine Docker
build command. The agent does not have access to the Docker socket.

Run an individual setup script from any working directory:

| Task | Setup |
| --- | --- |
| Smoke | `tasks/00_smoke_test/environment/setup.sh` |
| Isaac Lab robotics | `ACCEPT_EULA=Y PRIVACY_CONSENT=Y tasks/01_robotics_isaac/environment/setup.sh` |
| Parametric CAD | `tasks/02_parametric_cad/environment/setup.sh` |
| YOLO26/Hailo compiler | Set `HAILO_DFC_WHEEL_PATH`, then run `tasks/03_yolo26_hailo/environment/setup.sh` |
| YOLO26/Hailo Jetson target | Set `ENGBENCH_HAILO_SSH_TARGET`, `HAILORT_DEB_PATH`, and `HAILORT_DRIVER_DEB_PATH`, then run `tasks/03_yolo26_hailo/environment/setup_jetson.sh --check` |
| Multi-file debugging | `tasks/04_multifile_debugging/environment/setup.sh` |
| Factory game | `tasks/05_factory_game/environment/setup.sh` |

For Isaac Lab, the affirmative environment values are required only after the
operator has accepted NVIDIA's license and privacy terms. The companion
`tasks/01_robotics_isaac/environment/verify.sh` runs a small headless simulator
and PPO smoke job on the selected GPU. To choose a non-default GPU, set
`GPU_UUID` to a UUID reported by `nvidia-smi`.

The Hailo compiler image uses the licensed Hailo-8 DFC 3.x wheel on Linux
x86_64. HailoRT and its PCIe driver belong on the Linux ARM64 Jetson target, not in that
compiler image. First use `tasks/03_yolo26_hailo/environment/lock_vendor_packages.sh`
to create a small filename and SHA-256 lock from the authorized DFC and Jetson
runtime downloads; review and retain that lock with the task source. The
compiler setup stages only the DFC wheel in a temporary directory outside the
source tree. `setup_jetson.sh --check` validates the installed Jetson runtime
and physical Hailo-8; `--install` installs the matching locked runtime and
driver `.deb` files when necessary. The Python 3.10 ARM64 HailoRT binding wheel
is not part of this C++ runtime flow. Vendor packages remain outside Git.

For an Isaac task run, keep the accepted consent values in the process
environment after setup so both task validation and the isolated simulation
worker can pass them into the NVIDIA container:

```sh
export ACCEPT_EULA=Y PRIVACY_CONSENT=Y
uv run bench tasks validate robotics_isaac
uv run bench run --model fake --task robotics_isaac --profile standard
```

Only do this after accepting the applicable NVIDIA terms.

The convenience script attempts every setup and reports any operator-blocked
environment at the end:

```sh
ACCEPT_EULA=Y PRIVACY_CONSENT=Y scripts/setup_agent_environments.sh
```

It will exit nonzero when a required EULA opt-in, Hailo download, device, or
other setup prerequisite is missing. This makes unavailable environments
visible instead of silently presenting them as installed.
