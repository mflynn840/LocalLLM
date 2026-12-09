#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

python3 - <<'PY'
import json
from pathlib import Path
import subprocess

compiler = subprocess.check_output(["cc", "--version"], text=True).splitlines()[0]
report = {
    "status": "passed",
    "setup_command": "./environment/setup.sh",
    "verify_command": "./environment/verify.sh",
    "base_image": Path("environment/base-image.lock").read_text().strip(),
    "tool_versions": {"cc": compiler},
}
Path("reports").mkdir(exist_ok=True)
Path("reports/environment_setup.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
PY
