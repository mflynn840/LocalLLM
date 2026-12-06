#!/usr/bin/env bash
set -Eeuo pipefail

TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
BASE_IMAGE="$(<"${TASK_DIR}/environment/base-image.lock")"

if [[ "${ACCEPT_EULA:-}" != Y || "${PRIVACY_CONSENT:-}" != Y ]]; then
  echo 'Set ACCEPT_EULA=Y and PRIVACY_CONSENT=Y only after accepting the NVIDIA terms.' >&2
  exit 2
fi
if [[ -z "${HAILO_DFC_WHEEL_PATH:-}" || ! -f "${HAILO_DFC_WHEEL_PATH}" ]]; then
  echo 'Provide HAILO_DFC_WHEEL_PATH from the authorized Hailo download.' >&2
  exit 2
fi

DFC_FILENAME="$(basename -- "${HAILO_DFC_WHEEL_PATH}")"
if [[ ! "${DFC_FILENAME}" =~ ^hailo_dataflow_compiler-3\.[0-9.]+-py3-none-linux_x86_64\.whl$ ]]; then
  echo "Expected the Hailo-8 DFC 3.x Linux x86_64 wheel, got: ${DFC_FILENAME}" >&2
  exit 2
fi

LOCK_FILE="${HAILO_VENDOR_LOCK_PATH:-${TASK_DIR}/environment/vendor-packages.lock}"
if [[ ! -f "${LOCK_FILE}" || -L "${LOCK_FILE}" ]]; then
  echo "Vendor input lock is missing or unsafe: ${LOCK_FILE}" >&2
  echo 'Run environment/lock_vendor_packages.sh with the authorized packages and retain its small lock file.' >&2
  exit 2
fi
declare -A LOCKED_FILES=() LOCKED_HASHES=()
while IFS=' ' read -r key filename digest extra; do
  [[ -z "${key}" || "${key}" == \#* ]] && continue
  if [[ -n "${extra:-}" || ! "${digest:-}" =~ ^[0-9a-f]{64}$ ]]; then
    echo "Malformed vendor lock entry for ${key}." >&2
    exit 2
  fi
  case "${key}" in
    HAILO_DFC_WHEEL_PATH|HAILORT_DEB_PATH|HAILORT_DRIVER_DEB_PATH) ;;
    *) echo "Unexpected vendor lock key: ${key}" >&2; exit 2 ;;
  esac
  if [[ -n "${LOCKED_FILES[${key}]:-}" ]]; then
    echo "Duplicate vendor lock key: ${key}" >&2
    exit 2
  fi
  LOCKED_FILES["${key}"]="${filename}"
  LOCKED_HASHES["${key}"]="${digest}"
done <"${LOCK_FILE}"
if ((${#LOCKED_FILES[@]} != 3)); then
  echo 'Vendor lock must contain the DFC wheel and both Jetson runtime packages.' >&2
  exit 2
fi

DFC_HASH="$(sha256sum -- "${HAILO_DFC_WHEEL_PATH}" | awk '{print $1}')"
if [[ "${LOCKED_FILES[HAILO_DFC_WHEEL_PATH]}" != "${DFC_FILENAME}" || "${LOCKED_HASHES[HAILO_DFC_WHEEL_PATH]}" != "${DFC_HASH}" ]]; then
  echo "DFC wheel differs from ${LOCK_FILE}: ${DFC_FILENAME}" >&2
  exit 2
fi

docker info >/dev/null
docker pull "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
DFC_VENDOR_DIR="$(cd -- "$(dirname -- "${HAILO_DFC_WHEEL_PATH}")" && pwd)"
docker buildx build --pull --load --platform linux/amd64 \
  --build-context "hailo_vendor=${DFC_VENDOR_DIR}" \
  --build-arg "YOLO_BASE_IMAGE=${BASE_IMAGE}" \
  --build-arg "HAILO_DFC_WHEEL=${DFC_FILENAME}" \
  --build-arg "HAILO_DFC_SHA256=${DFC_HASH}" \
  --tag engbench-yolo-hailo:1.0 \
  --file "${TASK_DIR}/environment/Dockerfile" \
  "${BUILD_CONTEXT}"
docker image inspect --format 'YOLO/Hailo x86_64 compiler image ID: {{.Id}}' engbench-yolo-hailo:1.0
