#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

[[ "$(uname -m)" == x86_64 ]] || { echo 'Hailo DFC 3.x must run in the Linux x86_64 compiler environment' >&2; exit 2; }
command -v uv >/dev/null || { echo 'uv is missing from the pinned compiler image' >&2; exit 2; }
HAILO_DFC_PYTHON="${HAILO_DFC_PYTHON:-/opt/hailo-dfc/bin/python}"
"${HAILO_DFC_PYTHON}" -m pip show hailo-dataflow-compiler >/dev/null || { echo 'Hailo DFC is missing; use the pinned compiler image' >&2; exit 2; }
python3 -c 'import torch; assert torch.cuda.is_available()' || { echo 'CUDA-enabled PyTorch is missing; use the pinned compiler image' >&2; exit 2; }
unset VIRTUAL_ENV
export UV_PROJECT_ENVIRONMENT="${PWD}/.venv"
export XDG_CACHE_HOME="${PWD}/.cache/xdg"
export UV_CACHE_DIR="${PWD}/.cache/uv"
export TMPDIR="${PWD}/.cache/tmp"
export YOLO_CONFIG_DIR="${PWD}/.cache/ultralytics"
mkdir -p "$XDG_CACHE_HOME" "$UV_CACHE_DIR" "$TMPDIR" "$YOLO_CONFIG_DIR"
uv sync --locked --group dev --no-install-project
mkdir -p reports data artifacts
echo 'Python project dependencies synced from uv.lock; target runtime is linux/arm64 Jetson'
