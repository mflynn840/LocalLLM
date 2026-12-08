#!/usr/bin/env bash
set -Eeuo pipefail

TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="$(<"${TASK_DIR}/environment/base-image.lock")"
docker info >/dev/null
docker pull "${IMAGE}"
docker image inspect --format 'Advanced benchmark task image ID: {{.Id}}' "${IMAGE}"
