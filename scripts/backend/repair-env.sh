#!/usr/bin/env bash
set -euo pipefail

env_file="${1:?Usage: scripts/backend/repair-env.sh PATH_TO_ENV}"
[[ -f "$env_file" ]] || exit 0

python3 - "$env_file" <<'PY'
import re
import sys
from pathlib import Path

path = Path(sys.argv[1])
lines = path.read_text(encoding="utf-8").splitlines()
changed = False
for index, line in enumerate(lines):
    match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_]*)=(https?://.*<[^>]+>.*)", line)
    if match:
        lines[index] = f'{match.group(1)}="{match.group(2)}"'
        changed = True
if changed:
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
PY
