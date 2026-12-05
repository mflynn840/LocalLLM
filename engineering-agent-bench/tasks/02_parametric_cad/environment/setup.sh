#!/usr/bin/env bash
set -Eeuo pipefail

TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
BASE_IMAGE="$(<"${TASK_DIR}/environment/base-image.lock")"
docker info >/dev/null
docker pull "${BASE_IMAGE}"
docker build --pull \
  --build-arg "CAD_BASE_IMAGE=${BASE_IMAGE}" \
  --tag engbench-cad:1.0 \
  --file "${TASK_DIR}/environment/Dockerfile" \
  "${TASK_DIR}/environment"
docker image inspect --format 'CAD task image ID: {{.Id}}' engbench-cad:1.0
