#!/usr/bin/env bash
set -Eeuo pipefail

TASK_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
BASE_IMAGE="$(<"${TASK_DIR}/environment/base-image.lock")"

if [[ "${ACCEPT_EULA:-}" != Y || "${PRIVACY_CONSENT:-}" != Y ]]; then
  echo 'Set ACCEPT_EULA=Y and PRIVACY_CONSENT=Y only after accepting the NVIDIA terms.' >&2
  exit 2
fi
docker info >/dev/null

for variable in HAILO_DFC_WHEEL_PATH HAILORT_WHEEL_PATH HAILORT_DEB_PATH; do
  if [[ -z "${!variable:-}" || ! -f "${!variable}" ]]; then
    echo "Environment not built: provide ${variable} from the authorized Hailo download." >&2
    exit 2
  fi
done

LOCK_FILE="${HAILO_VENDOR_LOCK_PATH:-${TASK_DIR}/environment/vendor-packages.lock}"
if [[ ! -f "${LOCK_FILE}" || -L "${LOCK_FILE}" ]]; then
  echo "Vendor input lock is missing or unsafe: ${LOCK_FILE}" >&2
  echo 'Run environment/lock_vendor_packages.sh once with the approved downloads, then review and retain its small lock file.' >&2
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
    HAILO_DFC_WHEEL_PATH|HAILORT_WHEEL_PATH|HAILORT_DEB_PATH) ;;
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
  echo 'Vendor input lock must contain exactly the DFC wheel, HailoRT wheel, and HailoRT runtime package.' >&2
  exit 2
fi

for variable in HAILO_DFC_WHEEL_PATH HAILORT_WHEEL_PATH HAILORT_DEB_PATH; do
  path="${!variable}"
  filename="$(basename -- "${path}")"
  digest="$(sha256sum -- "${path}" | awk '{print $1}')"
  if [[ "${LOCKED_FILES[${variable}]}" != "${filename}" || "${LOCKED_HASHES[${variable}]}" != "${digest}" ]]; then
    echo "Vendor package differs from ${LOCK_FILE}: ${filename}" >&2
    exit 2
  fi
done

docker pull "${BASE_IMAGE}"
docker pull "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
BUILD_CONTEXT="$(mktemp -d)"
trap 'rm -rf -- "${BUILD_CONTEXT}"' EXIT
mkdir -p "${BUILD_CONTEXT}/wheels"
cp -- "${HAILO_DFC_WHEEL_PATH}" "${BUILD_CONTEXT}/wheels/"
cp -- "${HAILORT_WHEEL_PATH}" "${BUILD_CONTEXT}/wheels/"
cp -- "${HAILORT_DEB_PATH}" "${BUILD_CONTEXT}/wheels/"
docker build --pull \
  --build-arg "YOLO_BASE_IMAGE=${BASE_IMAGE}" \
  --build-arg "HAILO_DFC_WHEEL=$(basename -- "${HAILO_DFC_WHEEL_PATH}")" \
  --build-arg "HAILO_DFC_SHA256=${LOCKED_HASHES[HAILO_DFC_WHEEL_PATH]}" \
  --build-arg "HAILORT_WHEEL=$(basename -- "${HAILORT_WHEEL_PATH}")" \
  --build-arg "HAILORT_WHEEL_SHA256=${LOCKED_HASHES[HAILORT_WHEEL_PATH]}" \
  --build-arg "HAILORT_DEB=$(basename -- "${HAILORT_DEB_PATH}")" \
  --build-arg "HAILORT_DEB_SHA256=${LOCKED_HASHES[HAILORT_DEB_PATH]}" \
  --tag engbench-yolo-hailo:1.0 \
  --file "${TASK_DIR}/environment/Dockerfile" \
  "${BUILD_CONTEXT}"
docker image inspect --format 'YOLO/Hailo task image ID: {{.Id}}' engbench-yolo-hailo:1.0
