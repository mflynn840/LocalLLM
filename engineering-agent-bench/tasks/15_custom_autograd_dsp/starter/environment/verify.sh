#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

python3 - <<'PY'
import json
import platform
import sys
import torch
import torchvision
from pathlib import Path

if sys.version_info[:2] != (3, 12):
    raise SystemExit(f"expected Python 3.12, found {sys.version.split()[0]}")
report = {
    "status": "passed",
    "setup_command": "./environment/setup.sh",
    "verify_command": "./environment/verify.sh",
    "base_image": Path("environment/base-image.lock").read_text().strip(),
    "tool_versions": {"python": platform.python_version(), "python_implementation": platform.python_implementation(), "torch": torch.__version__, "torchvision": torchvision.__version__},
}
Path("reports").mkdir(exist_ok=True)
Path("reports/environment_setup.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
PY
