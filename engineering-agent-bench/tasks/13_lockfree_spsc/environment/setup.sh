#!/usr/bin/env bash
set -Eeuo pipefail

TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
docker info >/dev/null
docker build --tag local-ai-spsc:1.0 \
    --file "${TASK_DIR}/starter/environment/Dockerfile" "${TASK_DIR}/starter"
docker image inspect --format 'SPSC task image ID: {{.Id}}' local-ai-spsc:1.0
