#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

BASE_IMAGE="$(<environment/base-image.lock)"
mkdir -p reports
python - <<'PY'
import json
import platform
from importlib import metadata, util
from pathlib import Path

import numpy
import torch
for name in ("isaaclab", "rsl_rl"):
    if util.find_spec(name) is None:
        raise SystemExit(f"Required Isaac runtime module {name!r} is not importable")
import isaaclab
sim_version_path = Path("/isaac-sim/VERSION")
if not sim_version_path.is_file():
    raise SystemExit("Isaac Sim is missing from /isaac-sim")
versions = {
    "python": platform.python_version(),
    "isaaclab_image": Path("environment/base-image.lock").read_text().strip(),
    "isaaclab": metadata.version("isaaclab"),
    "isaaclab_source": str(Path(isaaclab.__file__).resolve()),
    "isaac_sim": sim_version_path.read_text().strip(),
    "rsl_rl": metadata.version("rsl-rl-lib"),
    "numpy": numpy.__version__,
    "pytorch": torch.__version__,
    "cuda_available": str(torch.cuda.is_available()).lower(),
}
if not torch.cuda.is_available():
    raise SystemExit("CUDA is not visible; verify inside the GPU-enabled Isaac Lab workbench")
if not Path("environment/Dockerfile").is_file():
    raise SystemExit("project Dockerfile is missing")
report = {
    "status": "passed",
    "setup_command": "./environment/setup.sh",
    "verify_command": "./environment/verify.sh",
    "base_image": Path("environment/base-image.lock").read_text().strip(),
    "tool_versions": versions,
}
Path("reports/environment_setup.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
PY
