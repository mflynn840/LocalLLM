#!/usr/bin/env bash
set -Eeuo pipefail

REPO_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
TASKS=(
  tasks/00_smoke_test
  tasks/01_robotics_isaac
  tasks/02_parametric_cad
  tasks/03_yolo26_hailo
  tasks/04_multifile_debugging
  tasks/05_factory_game
)
failures=0

for task in "${TASKS[@]}"; do
  setup="${REPO_ROOT}/${task}/environment/setup.sh"
  if [[ ! -x "${setup}" ]]; then
    echo "Missing executable environment setup: ${setup}" >&2
    failures=$((failures + 1))
    continue
  fi
  echo "Setting up ${task}"
  if ! "${setup}"; then
    echo "Setup blocked or failed: ${task}" >&2
    failures=$((failures + 1))
  fi
done

if (( failures > 0 )); then
  echo "${failures} environment(s) need operator action or repair." >&2
  exit 1
fi
echo 'All configured task images are available.'
