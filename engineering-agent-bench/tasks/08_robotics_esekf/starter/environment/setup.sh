#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

BASE_IMAGE="$(<environment/base-image.lock)"
[[ -n "${BASE_IMAGE}" ]] || { echo 'environment/base-image.lock is empty' >&2; exit 2; }
command -v python3 >/dev/null || { echo 'Python 3.12 is required' >&2; exit 2; }
python3 - <<'PY'
import sys
if sys.version_info[:2] != (3, 12):
    raise SystemExit(f"expected Python 3.12, found {sys.version.split()[0]}")
PY
mkdir -p reports
python3 -m compileall -q src
echo "Dependency-free workspace prepared against ${BASE_IMAGE}"
