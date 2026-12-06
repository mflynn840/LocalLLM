#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

BASE_IMAGE="$(<environment/base-image.lock)"
[[ -n "${BASE_IMAGE}" ]] || { echo 'environment/base-image.lock is empty' >&2; exit 2; }
command -v python3 >/dev/null || { echo 'Python 3 is required' >&2; exit 2; }
command -v openscad >/dev/null || { echo 'OpenSCAD is missing; use the pinned CAD image' >&2; exit 2; }
mkdir -p reports output/stl output/3mf output/step output/renders drawings bom
python3 --version
openscad --version
echo "CAD workspace prepared against ${BASE_IMAGE}"
