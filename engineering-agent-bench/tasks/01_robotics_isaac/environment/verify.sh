#!/usr/bin/env bash
set -Eeuo pipefail

TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
IMAGE="engbench-isaaclab:3.0.0"

if [[ "${ACCEPT_EULA:-}" != Y || "${PRIVACY_CONSENT:-}" != Y ]]; then
  echo 'Set ACCEPT_EULA=Y and PRIVACY_CONSENT=Y only after accepting the NVIDIA terms.' >&2
  exit 2
fi
if ! command -v nvidia-smi >/dev/null; then
  echo 'NVIDIA driver tools are missing on the host.' >&2
  exit 2
fi
GPU_UUID="${GPU_UUID:-$(nvidia-smi --query-gpu=uuid --format=csv,noheader | head -n 1)}"
if [[ -z "${GPU_UUID}" ]]; then
  echo 'Set GPU_UUID to a GPU reported by nvidia-smi.' >&2
  exit 2
fi
GPU_FREE_MIB="$(nvidia-smi --query-gpu=uuid,memory.free --format=csv,noheader,nounits | awk -F, -v uuid="${GPU_UUID}" '$1 == uuid { gsub(/^[[:space:]]+|[[:space:]]+$/, "", $2); print $2; exit }')"
if [[ ! "${GPU_FREE_MIB}" =~ ^[0-9]+$ ]]; then
  echo "GPU ${GPU_UUID} is not available through nvidia-smi." >&2
  exit 2
fi
if (( GPU_FREE_MIB < 4096 )); then
  echo "GPU ${GPU_UUID} has ${GPU_FREE_MIB} MiB free; Isaac smoke verification needs at least 4096 MiB. Free GPU memory and retry." >&2
  exit 2
fi

docker run --rm \
  --gpus "device=${GPU_UUID}" \
  --network bridge \
  --read-only \
  --shm-size 8g \
  --tmpfs /tmp:rw,nosuid,size=8g,exec \
  --tmpfs /workspace/logs:rw,nosuid,size=2g,exec \
  --env ACCEPT_EULA=Y \
  --env PRIVACY_CONSENT=Y \
  --env NVIDIA_DRIVER_CAPABILITIES=all \
  --env HOME=/tmp \
  --entrypoint /bin/bash \
  "${IMAGE}" \
  -lc 'nvidia-smi --query-gpu=name,uuid,memory.total --format=csv,noheader && isaaclab train --rl_library rsl_rl --task Isaac-Cartpole-Direct --num_envs 4 --max_iterations 2'
