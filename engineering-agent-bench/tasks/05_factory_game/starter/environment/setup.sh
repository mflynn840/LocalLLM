#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

BASE_IMAGE="$(<environment/base-image.lock)"
[[ -n "${BASE_IMAGE}" ]] || { echo 'environment/base-image.lock is empty' >&2; exit 2; }
command -v node >/dev/null || { echo 'Node.js 22 is required' >&2; exit 2; }
command -v npm >/dev/null || { echo 'npm is required' >&2; exit 2; }
[[ -f package-lock.json ]] || { echo 'package-lock.json is required; restore the checked-in lock or regenerate and review it before setup' >&2; exit 2; }
npm ci
mkdir -p reports
echo "Node project dependencies installed from the lockfile for ${BASE_IMAGE}"
