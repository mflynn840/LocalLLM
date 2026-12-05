#!/usr/bin/env bash
set -Eeuo pipefail

TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
BASE_IMAGE="$(<"${TASK_DIR}/environment/base-image.lock")"
docker info >/dev/null
docker pull "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
docker pull "${BASE_IMAGE}"
docker build --pull \
  --build-arg "GAME_BASE_IMAGE=${BASE_IMAGE}" \
  --tag engbench-game:1.0 \
  --file "${TASK_DIR}/environment/Dockerfile" \
  "${TASK_DIR}/environment"
docker image inspect --format 'Factory game task image ID: {{.Id}}' engbench-game:1.0
