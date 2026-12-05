#!/usr/bin/env bash
set -Eeuo pipefail

TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="$(<"${TASK_DIR}/environment/base-image.lock")"

if [[ "${ACCEPT_EULA:-}" != Y || "${PRIVACY_CONSENT:-}" != Y ]]; then
  echo 'Set ACCEPT_EULA=Y and PRIVACY_CONSENT=Y only after accepting the NVIDIA terms.' >&2
  exit 2
fi
if ! command -v nvidia-smi >/dev/null; then
  echo 'NVIDIA driver tools are missing on the host.' >&2
  exit 2
fi
docker info >/dev/null
docker pull "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
docker pull "${IMAGE}" || {
  echo 'Image pull failed. If NGC requests authentication, run docker login nvcr.io interactively and retry.' >&2
  exit 1
}
docker build --pull \
  --build-arg "ISAAC_BASE_IMAGE=${IMAGE}" \
  --tag engbench-isaaclab:3.0.0 \
  --file "${TASK_DIR}/environment/Dockerfile" \
  "${TASK_DIR}/environment"
docker image inspect --format 'Isaac Lab task image ID: {{.Id}}' engbench-isaaclab:3.0.0
