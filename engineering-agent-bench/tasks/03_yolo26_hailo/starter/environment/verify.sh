#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

python3 - <<'PY'
import importlib.metadata
import json
import platform
import subprocess
from pathlib import Path
import torch
import os

if platform.machine() not in ("x86_64", "AMD64"):
    raise SystemExit(f"expected x86_64 DFC compiler host, found {platform.machine()}")
dfc_python = os.environ.get("HAILO_DFC_PYTHON", "/opt/hailo-dfc/bin/python")
dfc_version = subprocess.run(
    [dfc_python, "-c", "import importlib.metadata; print(importlib.metadata.version('hailo-dataflow-compiler'))"],
    check=True,
    capture_output=True,
    text=True,
).stdout.strip()
if dfc_version != "3.34.0":
    raise SystemExit(f"expected Hailo DFC 3.34.0, found {dfc_version}")
if not torch.cuda.is_available():
    raise SystemExit("CUDA-enabled PyTorch is not visible in the compiler workbench")
uv_version = subprocess.run(["uv", "--version"], check=True, capture_output=True, text=True).stdout.strip()
if not Path("uv.lock").is_file():
    raise SystemExit("uv.lock is missing")
report = {
    "status": "passed",
    "setup_command": "./environment/setup.sh",
    "verify_command": "./environment/verify.sh",
    "base_image": Path("environment/base-image.lock").read_text().strip(),
    "tool_versions": {
        "python": platform.python_version(),
        "uv": uv_version,
        "hailo_dataflow_compiler": dfc_version,
        "pytorch": torch.__version__,
        "cuda_device": torch.cuda.get_device_name(0),
    },
    "deployment_architecture": "linux/arm64",
}
Path("reports").mkdir(exist_ok=True)
Path("reports/environment_setup.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
PY
