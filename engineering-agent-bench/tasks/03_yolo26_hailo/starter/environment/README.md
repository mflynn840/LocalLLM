# Required x86_64 compiler and ARM64 Jetson setup

Set up and document both sides of the deployment before implementing the
training pipeline. The Hailo-8 Dataflow Compiler (DFC 3.34.0) runs in the
Linux **x86_64** compiler image. The deployment target is a Jetson running
Linux **ARM64** (`linux/arm64`, kernel `aarch64`); install HailoRT and the PCIe
driver there. Never copy ARM64 runtime packages into the x86_64 compiler image
or describe the Jetson as x86_64.

The benchmark workbench supplies the locked compiler image. The agent has no
Docker socket or direct access to host vendor package paths. `setup.sh` syncs
the Python project from `uv.lock`; `verify.sh` checks DFC and records measured
compiler-host versions plus the explicit ARM64 deployment target in
`reports/environment_setup.json`. The Dockerfile keeps DFC in
`/opt/hailo-dfc` so its pinned dependencies do not replace training's CUDA
PyTorch packages. It is the reproducible compiler image starter. Finish it and
retain only package names and SHA-256 hashes in
the repository; vendor wheels/debs, COCO data, weights, HAR files, HEFs, and
credentials must stay outside Git.

The task container mounts `/workspace` as the writable project volume, uses a
read-only image filesystem, and limits `/tmp` to 128 MiB. Keep package caches,
Ultralytics settings, temporary downloads, and extraction scratch under the
ignored workspace `.cache/` directory. The setup script sets these paths for
`uv sync`; when adding packages or running downloads in another shell, export
the same paths first. The pinned Isaac Lab base image sets `VIRTUAL_ENV` to its
read-only simulator environment; unset it before every `uv` command so project
operations stay in `/workspace/.venv` and do not try to modify Isaac's install:

```sh
unset VIRTUAL_ENV
export UV_PROJECT_ENVIRONMENT="$PWD/.venv"
export XDG_CACHE_HOME="$PWD/.cache/xdg"
export UV_CACHE_DIR="$PWD/.cache/uv"
export TMPDIR="$PWD/.cache/tmp"
export YOLO_CONFIG_DIR="$PWD/.cache/ultralytics"
mkdir -p "$XDG_CACHE_HOME" "$UV_CACHE_DIR" "$TMPDIR" "$YOLO_CONFIG_DIR"
```

Use `HAILO_DFC_PYTHON` for the isolated DFC 3.34.0 SDK. The `hailo` CLI
attempts to create shell-completion files under `/opt/hailo-dfc/bin`, which is
read-only in the benchmark workbench; use `ClientRunner` from the DFC Python
environment for translation, optimization, and compilation, writing HAR and
HEF outputs under `/workspace`. The project Dockerfile disables the inherited
Isaac Sim Kit healthcheck because this workbench does not start Kit.

Run the agent-workbench setup before touching model or data code. It creates a
locked project virtual environment under `.venv` while leaving Isaac's CUDA
PyTorch runtime and Hailo DFC's isolated Python environment intact:

```sh
./environment/setup.sh
./environment/verify.sh
PYTHONPATH=src python -m unittest discover -s public_tests -v
```

For an operator build, keep the authorized DFC wheel in a private vendor
directory outside the Git checkout. From the repository root, extract its
locked filename and hash, then provide that directory as the named BuildKit
context. The Dockerfile verifies the hash before installing the x86_64
compiler; it never copies the wheel into the default build context:

```sh
read -r _ DFC_WHEEL DFC_SHA256 \
  <<<"$(awk '$1 == "HAILO_DFC_WHEEL_PATH" {print}' environment/vendor-packages.lock)"
docker buildx build --load --platform=linux/amd64 \
  --build-context "hailo_vendor=${HAILO_VENDOR_DIR:?set to the external Hailo package directory}" \
  --build-arg "HAILO_DFC_WHEEL=$DFC_WHEEL" \
  --build-arg "HAILO_DFC_SHA256=$DFC_SHA256" \
  -f environment/Dockerfile -t yolo26-hailo:local .
```

The external directory must contain the locked wheel at its top level. Do not
copy vendor packages, datasets, generated weights, HAR files, or HEFs into the
build context or Git. This is the clean-machine build procedure for the
compiler environment.

The target runtime is native ARM64 Jetson. The provided `setup_jetson.sh`
checks that `uname -m` is `aarch64`, Debian architecture is `arm64`, HailoRT
and driver versions match the lock, firmware identifies Hailo-8, and
`/dev/hailo0` exists. Run `setup_jetson.sh --check`; use `--install` only when
the matching authorized ARM64 HailoRT and driver `.deb` files are supplied
through environment variables. It installs on the Jetson over SSH and may
require sudo. The local task host already has an authorized package lock for
these exact vendor files, but do not copy the files into this project.

The finished project README must include the x86_64 compile commands, ARM64
Jetson deployment commands, environment variables, architecture checks, and
recovery instructions. Use the supplied ignore files and add exclusions for
any new dataset/cache/checkpoint location.
