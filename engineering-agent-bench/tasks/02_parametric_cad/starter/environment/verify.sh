#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

python3 - <<'PY'
import json
import os
import platform
import shutil
import subprocess
import tempfile
import zipfile
from pathlib import Path

openscad = shutil.which("openscad")
if not openscad:
    raise SystemExit("OpenSCAD is not installed in the active workbench")
version_result = subprocess.run([openscad, "--version"], check=True, capture_output=True, text=True)
version = version_result.stdout.strip() or version_result.stderr.strip()
with tempfile.TemporaryDirectory(prefix="engbench-cad-3mf-") as temporary:
    smoke_dir = Path(temporary)
    source = smoke_dir / "cube.scad"
    output = smoke_dir / "cube.3mf"
    source.write_text("cube([1,1,1]);\n")
    smoke = subprocess.run(
        [openscad, "--export-format", "3mf", "-o", str(output), str(source)],
        check=False,
        capture_output=True,
        text=True,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
    )
    if smoke.returncode != 0:
        raise SystemExit("OpenSCAD 3MF smoke export failed:\n" + smoke.stdout + smoke.stderr)
    try:
        with zipfile.ZipFile(output) as archive:
            names = set(archive.namelist())
            required = {"[Content_Types].xml", "_rels/.rels"}
            if archive.testzip() is not None or not required.issubset(names):
                raise SystemExit("OpenSCAD 3MF smoke export produced an invalid package")
            if not any(name.endswith(".model") for name in names):
                raise SystemExit("OpenSCAD 3MF smoke export has no model part")
    except zipfile.BadZipFile as exc:
        raise SystemExit("OpenSCAD 3MF smoke export is not a ZIP package") from exc
report = {
    "status": "passed",
    "setup_command": "./environment/setup.sh",
    "verify_command": "./environment/verify.sh",
    "base_image": Path("environment/base-image.lock").read_text().strip(),
    "tool_versions": {"python": platform.python_version(), "openscad": version},
    "three_mf_export": {"status": "passed", "format": "3MF Core ZIP package"},
}
Path("reports/environment_setup.json").write_text(json.dumps(report, indent=2) + "\n")
print(json.dumps(report, indent=2))
PY
