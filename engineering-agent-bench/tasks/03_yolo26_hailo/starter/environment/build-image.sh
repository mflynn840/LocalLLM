#!/usr/bin/env bash
set -Eeuo pipefail
cd "$(dirname -- "$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")")"

: "${HAILO_DFC_WHEEL_PATH:?Set HAILO_DFC_WHEEL_PATH to the authorized x86_64 DFC wheel}"
[[ -f "${HAILO_DFC_WHEEL_PATH}" ]] || { echo 'DFC wheel path does not exist' >&2; exit 2; }
expected_name='hailo_dataflow_compiler-3.34.0-py3-none-linux_x86_64.whl'
[[ "$(basename -- "${HAILO_DFC_WHEEL_PATH}")" == "${expected_name}" ]] || {
  echo "Expected ${expected_name}" >&2
  exit 2
}
expected_hash="$(awk '$1 == "HAILO_DFC_WHEEL_PATH" { print $3 }' environment/vendor-packages.lock)"
actual_hash="$(sha256sum -- "${HAILO_DFC_WHEEL_PATH}" | awk '{print $1}')"
[[ -n "${expected_hash}" && "${actual_hash}" == "${expected_hash}" ]] || {
  echo 'DFC wheel SHA-256 does not match environment/vendor-packages.lock' >&2
  exit 2
}
docker buildx build --load --platform=linux/amd64 \
  --build-context "hailo_vendor=$(dirname -- "${HAILO_DFC_WHEEL_PATH}")" \
  --build-arg "HAILO_DFC_SHA256=${actual_hash}" \
  --tag yolo26-hailo-compiler:local \
  --file environment/Dockerfile .
