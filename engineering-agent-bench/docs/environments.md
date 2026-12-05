# Reproducible task environments

Each agent environment is prepared by a checked-in shell script. Base images
are pinned by registry digest, custom CAD/browser images pin their direct OS
package versions, and JavaScript dependencies use the committed npm lockfile. The
scripts keep downloaded images in Docker's image store and never add simulator
images, private SDKs, model weights, datasets, CAD exports, videos, or build
caches to Git. Generated and large binary formats are ignored by the
repository-level `.gitignore`.

Run an individual setup script from any working directory:

| Task | Setup |
| --- | --- |
| Smoke | `tasks/00_smoke_test/environment/setup.sh` |
| Isaac Lab robotics | `ACCEPT_EULA=Y PRIVACY_CONSENT=Y tasks/01_robotics_isaac/environment/setup.sh` |
| Parametric CAD | `tasks/02_parametric_cad/environment/setup.sh` |
| YOLO26/Hailo | Set the three vendor file paths, then run `tasks/03_yolo26_hailo/environment/setup.sh` |
| Multi-file debugging | `tasks/04_multifile_debugging/environment/setup.sh` |
| Factory game | `tasks/05_factory_game/environment/setup.sh` |

For Isaac Lab, the affirmative environment values are required only after the
operator has accepted NVIDIA's license and privacy terms. The companion
`tasks/01_robotics_isaac/environment/verify.sh` runs a small headless simulator
and PPO smoke job on the selected GPU. To choose a non-default GPU, set
`GPU_UUID` to a UUID reported by `nvidia-smi`.

The Hailo image cannot be built without the licensed, version-matched Hailo
DFC wheel, HailoRT Python wheel, and runtime package. First use
`tasks/03_yolo26_hailo/environment/lock_vendor_packages.sh` to create a small
filename and SHA-256 lock from those authorized downloads; review and retain
that lock with the task source. Point
`HAILO_DFC_WHEEL_PATH`, `HAILORT_WHEEL_PATH`, and `HAILORT_DEB_PATH` to those
downloads. The script stages them in a temporary directory outside the source
tree, verifies each hash against the lock, and deletes the staging files after
the build. Physical Hailo validation
also needs its host driver and device.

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
