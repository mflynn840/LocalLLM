#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

BASE_IMAGE="$(<environment/base-image.lock)"
[[ -n "${BASE_IMAGE}" ]] || { echo 'environment/base-image.lock is empty' >&2; exit 2; }
command -v python3 >/dev/null || { echo 'Python 3.12 is required' >&2; exit 2; }
python3 - <<'PY'
import sys
import torch
import torchvision
if sys.version_info[:2] != (3, 12):
    raise SystemExit(f"expected Python 3.12, found {sys.version.split()[0]}")
if torch.__version__.split("+", 1)[0] != "2.5.1" or torchvision.__version__.split("+", 1)[0] != "0.20.1":
    raise SystemExit(f"expected torch 2.5.1 / torchvision 0.20.1, found {torch.__version__} / {torchvision.__version__}")
PY
mkdir -p reports
python3 -m compileall -q src
echo "PyTorch workspace prepared against ${BASE_IMAGE}"
