#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

BASE_IMAGE="$(<environment/base-image.lock)"
[[ -n "${BASE_IMAGE}" ]] || { echo 'environment/base-image.lock is empty' >&2; exit 2; }
command -v python >/dev/null || { echo 'Python from the Isaac Lab image is required' >&2; exit 2; }
command -v isaaclab >/dev/null || { echo 'isaaclab CLI is missing; use the pinned Isaac Lab image' >&2; exit 2; }
python - <<'PY'
import importlib.util
from pathlib import Path
for name in ("torch", "numpy", "isaaclab", "rsl_rl"):
    if importlib.util.find_spec(name) is None:
        raise SystemExit(f"{name} is unavailable; use the pinned Isaac Lab workbench image")
if not Path("/isaac-sim/VERSION").is_file():
    raise SystemExit("Isaac Sim is unavailable; use the pinned Isaac Lab workbench image")
import torch
if not torch.cuda.is_available():
    raise SystemExit("CUDA is unavailable; use the GPU-enabled Isaac Lab workbench")
PY
mkdir -p reports checkpoints
python -m compileall -q src
echo "Workspace prepared against ${BASE_IMAGE}"
