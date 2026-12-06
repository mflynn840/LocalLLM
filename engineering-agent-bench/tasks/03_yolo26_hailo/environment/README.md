# YOLO compiler image and Jetson runtime

The agent image is `engbench-yolo-hailo:1.0`. It runs on Linux x86_64 and
contains the Hailo-8 Dataflow Compiler (DFC 3.x) used to compile a task-created
ONNX model. The physical target is the ARM64 Jetson, where the HailoRT runtime
and PCIe driver are installed. Do not install ARM64 runtime packages into the
x86_64 compiler image, and do not commit SDK packages, model weights, or
credentials.

The compiler image preserves the official Isaac Lab Python environment on
`PATH` for CUDA PyTorch and training. It installs the DFC in a separate
`/opt/hailo-dfc` virtual environment so the compiler's pinned dependencies do
not replace the simulator's Python packages. Invoke compiler tools from that
virtual environment.

Set the package paths to authorized downloads and create a small checksum
lock. The lock contains only filenames and SHA-256 hashes:

```sh
HAILO_DFC_WHEEL_PATH=/path/to/dfc.whl \
HAILORT_DEB_PATH=/path/to/hailort_arm64.deb \
HAILORT_DRIVER_DEB_PATH=/path/to/hailort-pcie-driver.deb \
  tasks/03_yolo26_hailo/environment/lock_vendor_packages.sh
```

Review and retain `environment/vendor-packages.lock` with the task source.
Build the x86_64 compiler image with the Hailo DFC wheel:

```sh
ACCEPT_EULA=Y PRIVACY_CONSENT=Y \
HAILO_DFC_WHEEL_PATH=/path/to/hailo_dataflow_compiler-3.x-py3-none-linux_x86_64.whl \
  tasks/03_yolo26_hailo/environment/setup.sh
```

The setup checks the locked compiler hash and passes the authorized package
directory to BuildKit as an external named context. The wheel stays outside
the repository and is never copied into a temporary or default build context.
The task's `.dockerignore` also excludes downloaded datasets and generated
artifacts from the default context. The base image is pinned by digest, and the
task's portable evaluator uses its separate stock Python image.

## Jetson target

The Jetson setup checks the locked ARM64 HailoRT and driver packages against
the configured SSH target. It verifies ARM64 architecture, package versions,
the Hailo-8 device, and firmware without running agent-provided code:

```sh
export ENGBENCH_HAILO_SSH_TARGET=jetson
HAILORT_DEB_PATH=/path/to/hailort_4.24.0_arm64.deb \
HAILORT_DRIVER_DEB_PATH=/path/to/hailort-pcie-driver_4.24.0_all.deb \
  tasks/03_yolo26_hailo/environment/setup_jetson.sh --check
```

Use `--install` to install those exact locked `.deb` files on the Jetson if
needed; it uses `sudo apt-get` over SSH and may prompt for the Jetson account's
sudo authorization. It does not reboot the Jetson. The provided
`hailort-*-cp310-linux_aarch64.whl` is not used by this C++17/HailoRT CLI
workflow; the Jetson currently uses Python 3.12, while that wheel targets
Python 3.10.

Set `ENGBENCH_HAILO_SSH_TARGET` in the host environment when running the
benchmark to enable the independent hardware gate. The evaluator transfers
only `artifacts/hef/yolo26n_hailo8.hef`, checks that it targets Hailo-8, runs a
fixed `hailortcli` inference on the Jetson, records the returned metrics, and
removes the temporary remote files. It never forwards SSH credentials into
the agent container. The Hailo device must be idle for this check; another
process holding the device produces a `blocked` gate.
